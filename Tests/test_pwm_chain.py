"""Execute the actual exported ST bodies using a small, strict Python ST subset.

Not a PLC compiler. Supports only the statements/expressions used by this
PWM chain; unsupported syntax fails the test instead of being ignored.
Run: python -m unittest discover -s Tests -v
"""
import ast
import csv
import operator
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "//3. Output PWM - L05 assembly"
INT_MIN, INT_MAX = -32768, 32767
DINT_MIN, DINT_MAX = -2147483648, 2147483647
DINT_ARRAY = re.compile(r"ARRAY\s*\[0\.\.(\d+)\]\s+OF\s+DINT")


def rows(path):
    with (ROOT / path).open(encoding="utf-8", newline="") as f:
        return {r["Identifiers"]: r for r in csv.DictReader(f) if r["Identifiers"]}


def checked(value, kind="DINT"):
    if kind == "BOOL":
        if type(value) is not bool:
            raise AssertionError(f"Not BOOL: {value}")
    elif kind in {"INT", "UINT", "DINT"}:
        lo, hi = {"INT": (INT_MIN, INT_MAX), "UINT": (0, 65535),
                  "DINT": (DINT_MIN, DINT_MAX)}[kind]
        if type(value) is not int or not lo <= value <= hi:
            raise OverflowError(f"{kind}: {value}")
    return value


def defaults(decls):
    result = {}
    for name, row in decls.items():
        t = row["Type"]
        v = row["Initial Value"]
        if t == "BOOL":
            result[name] = v.upper() == "TRUE"
        elif t in {"INT", "UINT", "DINT"}:
            result[name] = checked(int(v) if v else 0, t)
        elif DINT_ARRAY.fullmatch(t):
            assert not v, "Array initializers not supported"
            result[name] = [0] * (int(DINT_ARRAY.fullmatch(t)[1])+1)
    return result


def trunc_div(a, b):
    if not b:
        raise ZeroDivisionError()
    return (-1 if (a < 0) != (b < 0) else 1) * (abs(a) // abs(b))


def expression(src, env):
    src = src.replace("DL_Corner.DINT_TO_INT", "DINT_TO_INT").replace("<>", "!=")
    src = re.sub(r"\bx\s*:=", "x=", src)
    # Comparison '=' is distinct from the named conversion argument 'x='.
    src = re.sub(r"(?<![<>=!x])=(?!=)", "==", src)
    for a, b in {"AND":"and", "OR":"or", "NOT":"not", "TRUE":"True", "FALSE":"False"}.items():
        src = re.sub(r"\b" + a + r"\b", b, src)
    node = ast.parse(" ".join(src.split()), mode="eval").body
    binops = {ast.Add: operator.add, ast.Sub: operator.sub,
              ast.Mult: operator.mul, ast.Div: trunc_div}
    compares = {ast.Eq: operator.eq, ast.NotEq: operator.ne,
                ast.Lt: operator.lt, ast.LtE: operator.le,
                ast.Gt: operator.gt, ast.GtE: operator.ge}

    def ev(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, bool):
            return n.value
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in binops:
            return checked(binops[type(n.op)](ev(n.left), ev(n.right)))
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.USub):
                return checked(-ev(n.operand))
            if isinstance(n.op, ast.Not):
                return not ev(n.operand)
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            return compares[type(n.ops[0])](ev(n.left), ev(n.comparators[0]))
        if isinstance(n, ast.BoolOp):
            return (all if isinstance(n.op, ast.And) else any)(ev(v) for v in n.values)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id in ("INT_TO_DINT", "DINT_TO_INT", "UINT_TO_INT", "INT_TO_UINT", "UINT_TO_DINT", "BOOL_TO_DINT"):
                if not n.args and len(n.keywords) == 1 and n.keywords[0].arg == "x":
                    value = ev(n.keywords[0].value)
                elif len(n.args) == 1 and not n.keywords:
                    value = ev(n.args[0])
                else:
                    raise AssertionError("Unsupported conversion call")
                source,dest=n.func.id.split("_TO_")
                checked(value,source)
                return checked(int(value) if source=="BOOL" else value,dest)
        raise AssertionError(f"Unsupported expression: {ast.dump(n)}")
    return ev(node)


TOKEN = re.compile(r"\s*(?:(IF|ELSIF)\b(.*?)\bTHEN\b|(ELSE)\b|(END_IF)\s*;|([^;]+);)", re.S)


def parse(src):
    src = re.sub(r"//[^\n]*", "", src).strip()
    tokens = []
    while src.strip():
        m = TOKEN.match(src)
        if not m:
            raise AssertionError(f"Unsupported ST: {src[:80]}")
        op, cond, els, end, stmt = m.groups()
        tokens.append((op or els or end or "STMT", cond or stmt or ""))
        src = src[m.end():]
    def block(i):
        statements = []
        while i < len(tokens):
            kind, value = tokens[i]
            if kind == "STMT":
                statements.append(("STMT", value.strip()))
                i += 1
            elif kind == "IF":
                branches = []
                while True:
                    k, cond = tokens[i]
                    body, i = block(i + 1)
                    branches.append((None if k == "ELSE" else cond, body))
                    if i >= len(tokens):
                        raise AssertionError("Missing END_IF")
                    if tokens[i][0] == "END_IF":
                        i += 1
                        break
                    if tokens[i][0] not in ("ELSIF", "ELSE") or k == "ELSE":
                        raise AssertionError("Invalid IF sequence")
                statements.append(("IF", branches))
            else:
                break
        return statements, i
    result, end = block(0)
    if end != len(tokens):
        raise AssertionError("Unexpected control token")
    return result


class Program:
    def __init__(self, csv_path, st_path, tail=False, include_globals=False):
        self.decls = rows(csv_path)
        text = (ROOT / st_path).read_text(encoding="utf-8")
        if tail:
            assert text.count(MARKER) == 1
            text = text[text.index(MARKER):]
        if tail or include_globals:
            self.decls.update(rows("all_globle.csv"))
        self.code = parse(text)
        self.inputs = {k for k,v in self.decls.items() if v["Class"] == "VAR_INPUT"}
        self.outputs = {k for k,v in self.decls.items() if v["Class"] == "VAR_OUTPUT"}
        self.inouts = {k for k,v in self.decls.items() if v["Class"] == "VAR_IN_OUT"}

    def run(self, values, calls=None):
        env = defaults(self.decls)
        def assign(name, value):
            if name not in self.decls:
                raise AssertionError(f"Undeclared variable {name}")
            t=self.decls[name]["Type"]
            array=DINT_ARRAY.fullmatch(t)
            if array:
                # Only whole-array input here is retained state supplied by the host harness.
                assert isinstance(value,list) and len(value)==int(array[1])+1
                env[name]=[checked(v,"DINT") for v in value]
            else:
                env[name] = checked(value,t)
        for k, v in values.items():
            assign(k, v)

        def execute(code):
            for kind, value in code:
                if kind == "IF":
                    for cond, body in value:
                        if cond is None or expression(cond, env):
                            execute(body)
                            break
                    continue
                indexed=re.fullmatch(r"(\w+)\[(\d+)\]\s*:=\s*(.+)",value,re.S)
                if indexed:
                    name,index,expr=indexed.groups()
                    assert name in self.decls and DINT_ARRAY.fullmatch(self.decls[name]["Type"])
                    index=int(index)
                    assert 0<=index<len(env[name]), f"Array index out of bounds: {name}[{index}]"
                    env[name][index]=checked(expression(expr,env),"DINT")
                    continue
                m = re.fullmatch(r"(\w+)\s*:=\s*(.+)", value, re.S)
                if m:
                    assign(m[1], expression(m[2], env))
                    continue
                m = re.fullmatch(r"(\w+)\s*\((.*)\)", value, re.S)
                if not m or not calls or m[1] not in calls:
                    raise AssertionError(f"Unsupported statement: {value}")
                target = calls[m[1]]
                args, dest, inout_dest = {}, {}, {}
                for part in m[2].split(","):
                    pin = re.fullmatch(r"\s*(\w+)\s*(:=|=>)\s*(.*?)\s*", part, re.S)
                    if not pin:
                        raise AssertionError(f"Unsupported call argument: {part}")
                    key, direction, val = pin.groups()
                    if direction == ":=":
                        assert key not in args
                        args[key] = expression(val, env)
                        if key in target.inouts:
                            if not re.fullmatch(r"\w+", val):
                                raise AssertionError(f"VAR_IN_OUT requires variable: {val}")
                            inout_dest[key] = val
                    else:
                        assert key not in dest
                        dest[key] = val
                assert set(args) == target.inputs | target.inouts, (m[1], args, target.inputs, target.inouts)
                assert set(dest) == target.outputs, (m[1], dest, target.outputs)
                output = target.run(args)
                for name, variable in (dest | inout_dest).items():
                    assign(variable, output[name])
        execute(self.code)
        return env


FN = Program("FN/FN_outPWM_K.csv", "FN/FN_outPWM_K.txt")
SVC = Program("SVC_PWM_Output.csv", "SVC_PWM_Output.txt")
APP = Program("POU_QS5_1.CSV", "POU_QS5_1.txt", tail=True)
CALLS = {"FN_outPWM_K": FN, **{f"myPWM_Output_CH{n}": SVC for n in (1,2,9)}}


def fn(**kwargs):
    result = FN.run(kwargs)
    return result["PWM_OUT"], result["Status"]


class TestPwmCalculation(unittest.TestCase):
    def test_mapping_vectors(self):
        for mv, lo, hi, expected in [
            (0,0,1000,0), (500,0,1000,500), (1000,0,1000,1000),
            (500,0,800,500), (500,200,800,500), (-100,0,1000,0),
            (1200,0,1000,1000), (333,0,800,333), (0,200,800,200),
            (500,300,300,300), (1000,0,0,0), (800,0,800,800), (900,0,800,800), (50,200,800,200)
        ]:
            with self.subTest(mv=mv, lo=lo, hi=hi):
                self.assertEqual(fn(MV_IN=mv,PWM_MIN=lo,PWM_MAX=hi),(expected,0))

    def test_full_int_input_span(self):
        self.assertEqual(fn(MV_MIN=-32768,MV_MAX=32767,MV_IN=0),(0,0))
        self.assertEqual(fn(MV_MIN=-32768,MV_MAX=32767,MV_IN=32767),(1000,0))

    def test_invalid_configuration(self):
        for params, status in [
            ({"MV_MAX":0},1), ({"MV_MAX":-1},1), ({"PWM_MIN":-1},2),
            ({"PWM_MAX":1001},2), ({"PWM_MIN":800,"PWM_MAX":700},2),
            ({"StepEnable":True,"StepSize":0},3),
            ({"StepEnable":True,"StepSize":-1},3),
            ({"MV_MAX":0,"PWM_MAX":1001,"StepEnable":True,"StepSize":0},1)
        ]:
            with self.subTest(params=params):
                self.assertEqual(fn(**params),(0,status))
        self.assertEqual(fn(MV_IN=450,StepEnable=False,StepSize=0),(450,0))

    def test_step(self):
        for pre, target, step, expected in [
            (400,450,100,450),(450,400,100,400),(400,800,100,500),
            (800,400,100,700),(0,850,100,100),(800,800,100,800),
            (0,1000,32767,1000),(400,800,1,401)
        ]:
            with self.subTest(pre=pre,target=target,step=step):
                self.assertEqual(fn(MV_IN=target,PWM_PRE=pre,StepEnable=True,StepSize=step),(expected,0))

    def test_hard_bounds_override_step(self):
        self.assertEqual(fn(MV_IN=1000,PWM_MIN=300,PWM_PRE=0,StepEnable=True),(300,0))
        self.assertEqual(fn(MV_IN=0,PWM_MAX=800,PWM_PRE=1000,StepEnable=True),(800,0))

    def test_monotonicity_and_exact_endpoints(self):
        for low, high in [(0,1000),(0,800),(200,800),(300,300)]:
            last = -1
            for mv in range(1001):
                pwm, status = fn(MV_IN=mv,PWM_MIN=low,PWM_MAX=high)
                self.assertEqual(status,0)
                self.assertEqual(pwm,max(low,min(high,mv)))
                self.assertGreaterEqual(pwm,last)
                last = pwm


class TestOutputService(unittest.TestCase):
    def test_gate_and_bounds(self):
        for request, enable, expected in [
            (500,True,500),(500,False,0),(0,True,0),(1000,True,1000),
            (-1,True,0),(1001,True,0),(32767,True,0)
        ]:
            with self.subTest(request=request,enable=enable):
                self.assertEqual(SVC.run({"PWM_IN":request,"outputEnable":enable})["PWM_OUT"],expected)


class TestL05Wiring(unittest.TestCase):
    def scan(self, **values):
        return APP.run({"ctlp_MV1_H":800,"ctlp_MV2_H":1000,
                        "controlScanPermit":True,"sensorInputValid_CH1":True,"sensorConfigValid_CH1":True,"controlMVLimitsValid":True,
                        "systemMode":1,"ctlp_runStop":1,**values},CALLS)

    def test_cooling_request_and_ch1_mirror(self):
        out=self.scan(ctlp_MV1=500,ctlp_MV2=650)
        self.assertEqual([out[k] for k in ("MV_CH1","MV_CH2","MV_CH9","MV_CH1_pre","MV_CH2_pre")],
                         [500,0,500,500,0])
        self.assertEqual((out["pwmCH2_request"],out["pwmCH2_status"]),(650,0))

    def test_cooling_reserved_always_disabled(self):
        # Even retained requests, stale output permissions and fan requests
        # must not generate a nonzero mapped CH2 command in this phase.
        for mode, run_stop in [(1,1),(1,0),(1,3),(2,1),(3,1)]:
            with self.subTest(mode=mode,run_stop=run_stop):
                out=self.scan(systemMode=mode,ctlp_runStop=run_stop,
                              ctlp_MV2=1000,ctlp_MV_fan=999,
                              MV_CH2_pre=800,pwmCH2_enable=True)
                self.assertEqual((out["pwmCH2_request"],out["pwmCH2_status"]),(1000,0))
                self.assertEqual((out["pwmCH2_enable"],out["MV_CH2"],out["MV_CH2_pre"]),
                                 (False,0,0))

    def test_zero_or_negative_with_nonzero_minimum(self):
        out=self.scan(ctlp_MV1=0,ctlp_MV1_L=200,ctlp_MV2=-1,ctlp_MV2_L=100,
                      MV_CH1_pre=500,MV_CH2_pre=600,pwmCH1_stepEnable=True,pwmCH2_stepEnable=True)
        self.assertEqual([out[k] for k in ("MV_CH1","MV_CH2","MV_CH9","MV_CH1_pre","MV_CH2_pre")],[0]*5)

    def test_recovery_uses_mapped_history(self):
        off=self.scan(ctlp_MV1=0,MV_CH1_pre=600,pwmCH1_stepEnable=True)
        on=self.scan(ctlp_MV1=1000,MV_CH1_pre=off["MV_CH1_pre"],pwmCH1_stepEnable=True)
        self.assertEqual((off["MV_CH1"],on["MV_CH1"],on["MV_CH9"]),(0,100,100))

    def test_invalid_range_and_recovery(self):
        bad=self.scan(ctlp_MV1=500,ctlp_MV1_H=1001,ctlp_MV2=300,MV_CH1_pre=700)
        self.assertEqual((bad["pwmCH1_status"],bad["MV_CH1"],bad["MV_CH9"],bad["MV_CH1_pre"],bad["MV_CH2"]),
                         (2,0,0,0,0))
        good=self.scan(ctlp_MV1=500,MV_CH1_pre=bad["MV_CH1_pre"])
        self.assertEqual((good["pwmCH1_status"],good["MV_CH1"]),(0,500))


if __name__ == "__main__":
    unittest.main(verbosity=2)
