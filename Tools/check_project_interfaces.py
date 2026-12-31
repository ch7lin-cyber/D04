"""Static CSV/ST interface audit for D04. No PLC compiler is implied."""
from pathlib import Path
import csv
import re
import json
import sys
from generate_l05_diagrams import ROOT, calls_from_source, TYPE

HEADER = ["Class","Identifiers","Address","Type","Initial Value","Comment"]
LIMITS={"INT":(-32768,32767),"UINT":(0,65535),"DINT":(-2147483648,2147483647)}
PRIMITIVE=set(LIMITS)|{"BOOL"}
CLASSES={"VAR","VAR_INPUT","VAR_OUTPUT","VAR_IN_OUT"}
IDENT=re.compile(r"^[A-Za-z_]\w*$")
CONVERSIONS={"INT_TO_DINT":("INT","DINT"),"UINT_TO_INT":("UINT","INT"),
             "INT_TO_UINT":("INT","UINT"),"DINT_TO_INT":("DINT","INT")}
ARRAY_TYPE=re.compile(r"ARRAY\s*\[0\.\.(\d+)\]\s+OF\s+DINT")
CONVERSIONS.update({"UINT_TO_DINT":("UINT","DINT"),"BOOL_TO_DINT":("BOOL","DINT")})
KEYWORDS={"IF","THEN","ELSIF","ELSE","END_IF","AND","OR","NOT","TRUE","FALSE",
          "DL_Corner","x",*CONVERSIONS}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def read_csv(path):
    with path.open(encoding="utf-8",newline="") as f:
        records=list(csv.reader(f))
    require(bool(records) and records[0]==HEADER, f"{path}: invalid CSV header")
    rows={}
    for i,record in enumerate(records[1:],2):
        require(len(record)==len(HEADER),f"{path}: record {i} has {len(record)} columns")
        row=dict(zip(HEADER,record))
        n,t,kind,v=row["Identifiers"],row["Type"],row["Class"],row["Initial Value"]
        require(bool(IDENT.fullmatch(n)),f"{path}: invalid identifier {n}")
        require(n.upper() not in {k.upper() for k in rows},f"{path}: duplicate {n}")
        require(kind in CLASSES,f"{path}: unsupported class {kind}")
        if t in LIMITS and v:
            lo,hi=LIMITS[t]
            require(bool(re.fullmatch(r"-?\d+",v)) and lo<=int(v)<=hi,
                    f"{path}: invalid {t} initializer {n}={v}")
        if t=="BOOL" and v:
            require(v in {"TRUE","FALSE"},f"{path}: invalid BOOL initializer {n}")
        rows[n]=row
    return rows


def code(path):
    return re.sub(r"//[^\n]*","",path.read_text(encoding="utf-8"))


def identifiers(body, allowed, context):
    unknown=set(re.findall(r"\b[A-Za-z_]\w*\b",body))-set(allowed)-KEYWORDS
    require(not unknown,f"{context}: undeclared / unsupported identifiers {sorted(unknown)}")


def compatible(value, expected, decls, context, writable=False):
    if value in decls:
        actual=decls[value]["Type"]
        require(actual==expected,f"{context}: {value} is {actual}, expected {expected}")
        return
    require(not writable,f"{context}: output / IN_OUT requires a declared variable: {value}")
    if value in ("TRUE","FALSE"):
        require(expected=="BOOL",f"{context}: BOOL literal bound to {expected}")
    elif re.fullmatch(r"-?\d+",value):
        require(expected in LIMITS,f"{context}: numeric literal bound to {expected}")
        lo,hi=LIMITS[expected]
        require(lo<=int(value)<=hi,f"{context}: literal {value} outside {expected}")
    else:
        m=re.fullmatch(r"(?:DL_Corner\.)?(\w+)\(\s*(?:x\s*:=\s*)?(\w+)\s*\)",value)
        require(bool(m) and m[1] in CONVERSIONS,f"{context}: unsupported binding {value}")
        src,dst=CONVERSIONS[m[1]]
        require(dst==expected and m[2] in decls and decls[m[2]]["Type"]==src,
                f"{context}: invalid conversion {value} -> {expected}")


def audit_debug_snapshot(main, decls):
    debug=main["debugVar"]
    size=ARRAY_TYPE.fullmatch(debug["Type"])
    require(size and int(size[1])==75, "debugVar must be DINT[0..75]")
    require(debug["Class"]=="VAR" and not debug["Address"] and not debug["Initial Value"],
            "debugVar must be an unaddressed local VAR")
    body=code(ROOT/"POU_QS5_1.txt")
    # Snapshot only after final output call; no reads or writes in control logic.
    prefix,sep,suffix=body.partition("debugVar[0]")
    require(sep and not re.search(r"\bdebugVar\b",prefix),"debugVar used before snapshot")
    require(re.search(r"myPWM_Output_CH9\s*\([^;]+\);\s*$",prefix,re.S),
            "debug snapshot must follow final CH9 mapping")
    entries=re.findall(r"debugVar\[(\d+)\]\s*:=\s*([^;]+);",sep+suffix)
    require([int(i) for i,_ in entries]==list(range(76)), "debugVar indices missing/duplicated")
    require(not re.sub(r"debugVar\[\d+\]\s*:=\s*[^;]+;","",sep+suffix).strip(),
            "debug snapshot must be final and only write array elements")
    for index,expr in entries:
        require(not re.search(r"\bdebugVar\b",expr), "debugVar cannot be read by snapshot")
        compatible(expr.strip(),"DINT",decls,f"debugVar[{index}]")
    return len(entries)


def audit():
    globals_=read_csv(ROOT/"all_globle.csv")
    main=read_csv(ROOT/"POU_QS5_1.CSV")
    require(not ({k.upper() for k in globals_}&{k.upper() for k in main}),"POU/global name collision")
    decls={**globals_,**main}
    addresses=[]
    for n,row in globals_.items():
        a=row["Address"]
        require(bool(re.fullmatch(r"%MW\d+",a)),f"Global {n}: missing/unsupported address")
        addresses.append(a)
    require(len(addresses)==len(set(addresses)),"Duplicate global addresses")
    local={}
    for folder in [ROOT,ROOT/"FB_",ROOT/"FN"]:
        for csv_path in sorted(folder.iterdir()):
            if not csv_path.is_file() or csv_path.suffix.lower()!=".csv" or csv_path.name in ("all_globle.csv","POU_QS5_1.CSV"):
                continue
            st=csv_path.with_suffix(".txt")
            require(st.is_file(),f"Missing ST pair for {csv_path.name}")
            require(csv_path.stem not in local,f"Duplicate local block {csv_path.stem}")
            rows=read_csv(csv_path)
            for name,r in rows.items():
                require(r["Type"] in PRIMITIVE,f"{csv_path.name}: unexpected type {r['Type']} for {name}")
                require(not r["Address"],f"{csv_path.name}: L03/L04 cannot own global address")
            identifiers(code(st),rows,st.name)
            local[csv_path.stem]=rows
    for folder in [ROOT/"FB_",ROOT/"FN"]:
        for st in folder.glob("*.txt"):
            require(st.stem in local,f"Missing CSV pair for {st.name}")
    for st in ROOT.glob("SVC_*.txt"):
        require(st.stem in local,f"Missing CSV pair for {st.name}")
    for n,row in main.items():
        t=row["Type"]
        require(t in PRIMITIVE or t in local or "." in t or (n=="debugVar" and ARRAY_TYPE.fullmatch(t)),f"Unknown POU type {t} for {n}")
    checked_calls=0; checked_pins=0; external=[]; used=set(); all_pin_names=set(); all_calls=set()
    for section,name,pins in calls_from_source():
        all_calls.add(name)
        all_pin_names.update(p for p,_,_ in pins)
        t=main[name]["Type"] if name in main else name
        require(name in main or name.startswith("FN_"),f"Unknown called instance {name}")
        require(TYPE[name]==t or (name not in main and TYPE[name]==name+" (external)"),
                f"L05-{section} {name}: diagram type differs from declaration")
        bindings={pin:(op,val) for pin,op,val in pins}
        require(len(bindings)==len(pins),f"{name}: duplicate binding")
        if t not in local:
            external.append({"section":section,"call":name,"type":TYPE[name],"bindings":len(pins)})
            # External declaration unavailable: check bound identifiers only.
            for pin,(op,val) in bindings.items():
                identifiers(val,decls,f"{name}.{pin}")
                if op=="=>":require(val in decls,f"{name}.{pin}: undeclared output target")
            continue
        used.add(t)
        interface={n:r for n,r in local[t].items() if r["Class"]!="VAR"}
        require(set(bindings)==set(interface),f"L05-{section} {name}: missing/extra pins {set(bindings)^set(interface)}")
        for pin,(op,val) in bindings.items():
            r=interface[pin]
            require(op==("=>" if r["Class"]=="VAR_OUTPUT" else ":="),f"{name}.{pin}: wrong binding direction")
            compatible(val,r["Type"],decls,f"{name}.{pin}",writable=r["Class"] in {"VAR_OUTPUT","VAR_IN_OUT"})
            checked_pins+=1
        checked_calls+=1
    identifiers(code(ROOT/"POU_QS5_1.txt"),set(decls)|all_calls|all_pin_names,"POU_QS5_1.txt")
    debug_slots=audit_debug_snapshot(main,decls)
    return {"debug_slots":debug_slots,"csv_files":len(local)+2,"local_blocks":len(local),"global_words":len(addresses),
            "main_declarations":len(main),"local_call_sites":checked_calls,"local_pin_bindings":checked_pins,
            "external_call_sites":external,"unused_local_blocks":sorted(set(local)-used)}


if __name__=="__main__":
    try:
        print(json.dumps(audit(),indent=2,ensure_ascii=False))
    except (AssertionError,ValueError) as e:
        print(f"FAIL: {e}",file=sys.stderr)
        raise SystemExit(1)
