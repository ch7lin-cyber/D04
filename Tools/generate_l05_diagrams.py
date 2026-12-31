"""Generate editable diagrams.net XML and a pin table from actual L05 ST calls.

Run from any directory: python Tools/generate_l05_diagrams.py [--check]
No third-party modules. APP sections are not separate scheduled POUs.
"""
from pathlib import Path
import base64
import csv
import re
import sys
import urllib.parse
import zlib
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ST = ROOT / "POU_QS5_1.txt"
DIAGRAM = ROOT / "Docs/L05_TASK_ASSEMBLY.drawio"
PINMAP = ROOT / "Docs/L05_PIN_MAP.md"

COLORS = {
    "L05": ("#EDE9FE", "#7C3AED"),
    "L04": ("#DCFCE7", "#15803D"),
    "L03": ("#DBEAFE", "#2563EB"),
    "IO": ("#F1F5F9", "#64748B"),
    "fault": ("#FEE2E2", "#B91C1C"),
}
SECTIONS = [
    ("00", "APP_SensorConfiguration", "staged request / Apply", "control config validator",
     "SVC_AnalogInputConfig query / apply", "ApplyStatus / current Type, SV, Alarm"),
    ("01", "APP_SensorProcessing", "snapshot / range / plausibility / LPF", "type/config check, PV guard, LPF",
     "SVC_AnalogInput + Config query", "PV / sensorInputValid / sensorConfigValid"),
    ("02", "APP_TaskDelegate_PreControl", "limits / fault / type change / recovery", "FN_ValidateMVLimits ×2", "—",
     "systemMode / controlScanPermit / Stop"),
    ("03", "APP_ControlLoop", "stage owner / re-AT / AT, PID+FF, Ctest or Stop", "AT / PID / FF / Ctest / MV normalize",
     "—", "wide MV / normalized MV / controlMVStatus"),
    ("04", "APP_AlarmLogic", "valid PV + config → Alarm → Logic", "Alarm / Logic",
     "—", "ctlp_DO / mylogic1_result / validity"),
    ("05", "APP_SystemEvent", "invalid Alarm / overtemperature latch", "—", "—",
     "final mode / RunStop / MV / fan request"),
    ("06", "APP_DO_Output", "fault priority / source select", "—", "SVC_DO_Output",
     "DO_PIN %MW91 (DO0…3)"),
    ("07", "APP_PWM_Output", "direct limit / permission / final history", "FN_outPWM_K direct limit (CH1/2)",
     "SVC_PWM_Output CH1, CH2, CH9", "MV_CH1 %MW108 / CH2 %MW109 / CH9 %MW116"),
]
TYPE = {
    "myAnalogInputConfigReq_CH1":"SVC_AnalogInputConfig",
    "myAnalogInputConfigApply_CH1":"SVC_AnalogInputConfig",
    "myControlConfigReq_CH1":"FB_ValidateControlConfig",
    "myAnalogInput_CH1":"SVC_AnalogInput",
    "mySensorTypeCheck":"FB_sensorTypeCheck",
    "myAnalogInputConfigActive_CH1":"SVC_AnalogInputConfig",
    "myControlConfigActive_CH1":"FB_ValidateControlConfig",
    "myPVPlausibility_CH1":"FB_PVPlausibility",
    "FN_sensorLPF":"FN_sensorLPF (external)",
    "myDELTA_DT_AT":"DL_SSM_CTRL_LIB.FB_AT",
    "myDELTA_DT_PID_FB":"DL_SSM_CTRL_LIB.FB_PID_FB_CONTROL",
    "FN_FFcontrol_Linear":"FN_FFcontrol_Linear (external)",
    "FN_ControlMV_Normalize":"FN_ControlMV_Normalize",
    "FN_ValidateMVLimits":"FN_ValidateMVLimits",
    "myCtest":"DL_SSM_FB_LIB.DFB_myCtest",
    "myAlarm":"DL_SSM_FB_LIB.DFB_APP_USER_ALARM",
    "myLogic":"DL_SSM_FB_LIB.DFB_APP_USER_LOGIC",
    "myDO_Output":"SVC_DO_Output",
    "FN_outPWM_K":"FN_outPWM_K",
    "myPWM_Output_CH1":"SVC_PWM_Output",
    "myPWM_Output_CH2":"SVC_PWM_Output",
    "myPWM_Output_CH9":"SVC_PWM_Output",
}
LABELS = {
    "myAnalogInput_CH1": "L03",
    "myAnalogInputConfigReq_CH1":"L03", "myAnalogInputConfigApply_CH1":"L03",
    "myAnalogInputConfigActive_CH1":"L03",
    "myDO_Output": "L03",
    "myPWM_Output_CH1": "L03", "myPWM_Output_CH2": "L03", "myPWM_Output_CH9": "L03",
}
# These inout directions reflect the existing host stubs/usage; real library
# declarations are not in the repo. Other := bindings are shown as SOURCE.
INOUT = {("myDELTA_DT_AT","AT_stage"),("myDELTA_DT_PID_FB","PID_stage"),
         ("myCtest","C_test_stage"),("myCtest","C_test_count"),
         ("FN_sensorLPF","sensorValue_pre"),
         *{("myPVPlausibility_CH1",pin) for pin in ("acceptedPV","acceptedKnown","recovering","recoveryPV","recoveryCount","rebaseActive","rebasePV")}}

def calls_from_source():
    source = ST.read_text(encoding="utf-8")
    parts = re.split(r"^// \[L05-(\d\d)\] (APP_\w+)\s*$", source, flags=re.M)
    assert len(parts) == 25, "Expected eight APP sections"
    result = []
    for i in range(1,len(parts),3):
        section, app, body = parts[i:i+3]
        body = re.sub(r"//[^\n]*", "", body)
        for m in re.finditer(r"^[ \t]*(?!(?:IF|ELSIF|AND|OR|NOT)\b)(\w+)\s*\(([\s\S]*?)\);", body, re.M):
            name, args = m.groups()
            if name not in TYPE:
                raise ValueError(f"Unknown call {name}")
            pins=[]
            for arg in args.split(","):
                a=re.fullmatch(r"\s*(\w+)\s*(:=|=>)\s*(.*?)\s*", arg, re.S)
                if not a:
                    raise ValueError(f"Unknown binding: {arg}")
                pin, op, val = a.groups()
                pins.append((pin,op," ".join(val.split())))
            result.append((section, name, pins))
    return result


class Page:
    def __init__(self, doc, name, w, h, note):
        self.seq=0
        d=ET.SubElement(doc,"diagram",id=f"page-{len(doc)}",name=name)
        m=ET.SubElement(d,"mxGraphModel",dx="1420",dy="900",grid="1",gridSize="10",
                        guides="1",tooltips="1",connect="1",arrows="1",fold="1",
                        page="1",pageScale="1",pageWidth=str(w),pageHeight=str(h),math="0",shadow="0")
        self.root=ET.SubElement(m,"root")
        ET.SubElement(self.root,"mxCell",id="0")
        ET.SubElement(self.root,"mxCell",id="1",parent="0")
        self.label(30,18,w-60,36,name,24,bold=True)
        self.label(30,62,w-60,38,note,13)
    def ident(self):
        self.seq+=1
        return f"v{self.seq}"
    def node(self,x,y,w,h,value,style):
        k=self.ident()
        c=ET.SubElement(self.root,"mxCell",id=k,value=value,style=style,vertex="1",parent="1")
        ET.SubElement(c,"mxGeometry",x=str(x),y=str(y),width=str(w),height=str(h),**{"as":"geometry"})
        return k
    def label(self,x,y,w,h,value,size=13,bold=False,align="left",color="#182235"):
        return self.node(x,y,w,h,value,f"text;html=0;strokeColor=none;fillColor=none;"
                f"align={align};verticalAlign=middle;whiteSpace=wrap;overflow=hidden;"
                f"fontSize={size};fontStyle={1 if bold else 0};fontColor={color};spacing=2;")
    def box(self,x,y,w,h,text,kind="L05",size=14,bold=False):
        fill,stroke=COLORS[kind]
        return self.node(x,y,w,h,text,
            f"rounded=1;arcSize=8;whiteSpace=wrap;html=0;fillColor={fill};strokeColor={stroke};"
            f"fontColor=#182235;fontSize={size};fontStyle={1 if bold else 0};spacing=6;")
    def port(self,x,y,color="#64748B"):
        return self.node(x-3,y-3,6,6,"",f"ellipse;aspect=fixed;fillColor={color};strokeColor={color};")
    def edge(self,a,b,label="",dashed=False,start=False,exit=None,entry=None,route=None):
        k=self.ident()
        style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=0;strokeColor=#64748B;strokeWidth=1.4;endArrow=block;endFill=1;fontSize=12;labelBackgroundColor=#FFFFFF;"
        if dashed:style+="dashed=1;"
        if start:style+="startArrow=block;startFill=1;"
        if exit:style+=f"exitX={exit[0]};exitY={exit[1]};exitPerimeter=1;"
        if entry:style+=f"entryX={entry[0]};entryY={entry[1]};entryPerimeter=1;"
        c=ET.SubElement(self.root,"mxCell",id=k,value=label,style=style,edge="1",parent="1",source=a,target=b)
        g=ET.SubElement(c,"mxGeometry",relative="1",**{"as":"geometry"})
        if route:
            points=ET.SubElement(g,"Array",**{"as":"points"})
            for x,y in route:ET.SubElement(points,"mxPoint",x=str(x),y=str(y))
        return k

def sequence(doc):
    p=Page(doc,"01 — L05 Task Sequence",1570,1240,
           "One cyclic POU • vertical arrows = scan order. Adjacent L04 / L03 boxes list calls within each L05 section.")
    p.label(40,103,170,28,"Scan order",16,True)
    p.label(220,103,460,28,"L05  POU_QS5_1",16,True)
    p.label(720,103,220,28,"L04  calculation",16,True)
    p.label(970,103,220,28,"L03  I/O mapping",16,True)
    p.label(1220,103,320,28,"Result / decision",16,True)
    prev=None
    for i,(idx,name,meaning,l04,l03,result) in enumerate(SECTIONS):
        y=148+i*123
        p.label(40,y,170,75,f"L05-{idx}",20,True)
        n=p.box(220,y,460,78,name+"\n"+meaning,"L05",15,True)
        if prev:p.edge(prev,n,exit=(.5,1),entry=(.5,0))
        prev=n
        # Calls are shown as aligned reference boxes, not serial data edges.
        p.box(720,y,220,78,l04,"L04",13)
        p.box(970,y,220,78,l03,"L03",13)
        p.box(1220,y,320,78,result,"IO",13)
        # Short line only from the APP to the call reference column, no crossed lines.
        if l04!="—":
            a=p.port(680,y+39);b=p.port(720,y+39);p.edge(a,b,dashed=True)
    p.label(220,1140,1280,60,"Next scan: mapped MV_CH1 / MV_CH2 become PWM_PRE; sensor type / LPF history retained. "
            "Task period is configured externally; no wall-clock timing is asserted.",14)

def pin_card(p,x,y,name,pins,title=None):
    kind=LABELS.get(name,"L04")
    fill,stroke=COLORS[kind]
    width=780; row=27
    height=65+len(pins)*row+13
    p.node(x,y,width,height,"",f"rounded=1;arcSize=5;strokeColor={stroke};fillColor=#FFFFFF;")
    p.label(x+12,y+5,width-24,27,f"{kind}  {title or name}",16,True)
    p.label(x+12,y+32,width-24,24,TYPE[name],12,False,color=stroke)
    # Center FB pin area. Row labels in the source/target columns are exact ST bindings.
    p.node(x+307,y+60,166,len(pins)*row,"",f"rounded=0;strokeColor={stroke};fillColor={fill};")
    for i,(pin,op,val) in enumerate(pins):
        yc=y+60+i*row+row/2
        if op==":=":
            p.label(x+10,yc-12,268,24,val,11,align="right")
            p.label(x+309,yc-12,162,24,pin,11,align="left")
            a=p.port(x+283,yc); b=p.port(x+307,yc,stroke)
            p.edge(a,b,start=(name,pin) in INOUT)
        else:
            p.label(x+500,yc-12,270,24,val,11)
            p.label(x+309,yc-12,162,24,pin,11,align="right")
            a=p.port(x+473,yc,stroke);b=p.port(x+496,yc);p.edge(a,b)
        # Pin names too long for the 166px area are placed across the FB width;
        # full, exact spelling is also in L05_PIN_MAP.md.
    return height

def pins_page(doc,title,entries,note):
    col_y=[126,126]
    # Balanced two columns of independent cards; exact order is in the task sequence.
    layout=[]
    for section,name,pins in entries:
        col=min(range(2),key=lambda n:col_y[n])
        y=col_y[col]
        caption=name
        if name=="FN_ValidateMVLimits":caption+=f" ({'CH1' if any(v=='ctlp_MV1_L' for _,_,v in pins) else 'CH2'})"
        if name=="FN_outPWM_K":caption+=f" ({'CH1' if any(v=='ctlp_MV1' for _,_,v in pins) else 'CH2'})"
        layout.append((30+805*col,y,name,pins,caption))
        col_y[col]+=65+len(pins)*27+13+24
    p=Page(doc,title,1640,max(col_y)+55,note)
    for x,y,name,pins,caption in layout:
        pin_card(p,x,y,name,pins,caption)

def state(doc):
    p=Page(doc,"07 — System Mode & Output Priority",1480,1040,
        "Mode 3 is latched; input and configuration faults never release it. All transitions are in L05.")
    normal=p.box(80,215,300,105,"Mode 1\nNormal control / stopped","L05",17,True)
    input_fault=p.box(540,135,300,100,"Mode 2\nSensor input invalid","fault",17,True)
    config_fault=p.box(540,365,300,100,"Mode 4\nSensor / MV limits invalid","fault",17,True)
    protection=p.box(1070,215,320,105,"Mode 3\nOvertemperature latched","fault",17,True)
    p.edge(normal,input_fault,"PV invalid",exit=(1,.25),entry=(0,.5))
    p.edge(normal,config_fault,"PV valid / config invalid",exit=(1,.75),entry=(0,.5))
    p.edge(input_fault,normal,"Both valid → Stop",exit=(.25,1),entry=(.65,0),
           route=[(615,280),(275,280),(275,205)])
    p.edge(config_fault,normal,"Both valid → Stop",exit=(.25,0),entry=(.7,1),
           route=[(615,340),(290,340)])
    p.edge(input_fault,config_fault,"PV valid / config invalid",exit=(.25,1),entry=(.25,0))
    p.edge(config_fault,input_fault,"PV invalid",exit=(.75,0),entry=(.75,1))
    p.edge(normal,protection,"valid Alarm=1 + MV1 > 0",exit=(.5,0),entry=(.5,0),
           route=[(230,120),(1230,120)])
    p.edge(protection,normal,"Valid + raw & filtered PV < 350 + Alarm=0 → Stop",
           exit=(.5,1),entry=(.5,1),route=[(1230,540),(230,540)])
    p.label(900,345,535,90,"Mode 3 remains latched on invalid PV/config/Alarm, active Alarm, "
            "or temperature not below 350 (35.0°C).",14,True,color="#B91C1C")
    p.box(80,650,610,210,"DO priority (L05-06)\n1. Mode 3 override → mask 1 (default)\n"
          "2. PV invalid → fault mask 1\n3. Sensor / MV limit configuration invalid → fault mask 1\n"
          "4. Invalid mode / Alarm / source / Logic → 0\n5. Otherwise valid Logic or Alarm",
          "L05",15)
    p.box(740,650,650,210,"PWM permission (L05-07)\nCH1: valid PV + config + MV limits + permit + Mode 1\n"
          "+ Run/Test + positive MV + PWM status=0\nCH2: enable FALSE (reserved cooling fan)\n"
          "CH9: mirror final CH1 command\nStop/fault → final heating command 0",
          "L05",15)
    p.label(80,890,1320,75,"PV jump or invalid → 3 plausible scans; recovery remains Stop. Type change or recovery scan: stage=1, clear re-AT, MV1/MV2=0. "
            "AT_ok reset on type change. Explicit Run required; no physical polarity or independent hardware safety is asserted.",14)

def create():
    calls=calls_from_source()
    assert len(calls)==24, f"Unexpected number of call sites: {len(calls)}"
    doc=ET.Element("mxfile",host="app.diagrams.net",compressed="true",type="device")
    sequence(doc)
    pins_page(doc,"02 — Configuration Request Pins",[c for c in calls if c[0]=="00"],
              "L03 type query → L04 control-value validation → L05 authorization → L03 type mapping.")
    pins_page(doc,"03 — Sensor / Pre-Control Pins",[c for c in calls if c[0] in ("01","02")],
              "L03 snapshot + type capability. L04 change detection, control-value validation, PV plausibility, LPF and MV limits.")
    pins_page(doc,"04 — Control Loop Pins",[c for c in calls if c[0]=="03"],
              "AT, PID+FF or Ctest selected by L05. Two-headed source lines denote existing inferred IN_OUT pins.")
    pins_page(doc,"05 — Alarm / Logic Pins",[c for c in calls if c[0]=="04"],
              "Alarm and Logic only on valid PV/config; Logic only after binary Alarm result check.")
    pins_page(doc,"06 — DO / PWM Output Pins",[c for c in calls if c[0] in ("06","07")],
              "L05 owns requests and permission; L03 is the sole mapped writer. CH2 permission always FALSE.")
    state(doc)
    # Standard diagrams.net compressed page format: URL encode, raw DEFLATE,
    # base64. Keeps the multi-page file compact and editable.
    for page in doc.findall("diagram"):
        model=page.find("mxGraphModel")
        raw=ET.tostring(model,encoding="unicode")
        urlencoded=urllib.parse.quote(raw,safe="~!*'()-._").encode("ascii")
        compressor=zlib.compressobj(level=9,wbits=-15)
        page.text=base64.b64encode(compressor.compress(urlencoded)+compressor.flush()).decode("ascii")
        page.remove(model)
    ET.indent(doc,space="  ")
    xml='<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(doc,encoding="unicode")+"\n"
    decls={}
    for file in (ROOT/"POU_QS5_1.CSV",ROOT/"all_globle.csv"):
        with file.open(encoding="utf-8",newline="") as f:
            decls.update({r["Identifiers"]:r["Type"] for r in csv.DictReader(f) if r["Identifiers"]})
    def bound_type(val):
        if val in decls:return decls[val]
        if val in ("TRUE","FALSE"):return "BOOL literal"
        if re.fullmatch(r"-?\d+",val):return "numeric literal"
        if val.startswith("INT_TO_UINT("):return "UINT (conversion)"
        return "expression"
    md=["# L05 — actual ST pin bindings", "",
        "Generated by `Tools/generate_l05_diagrams.py` from `POU_QS5_1.txt`.",
        "Each row records an actual call-site binding. `:=` is a supplied argument (may be IN_OUT); "
        "`=>` is an output binding. The type column is the bound POU/global variable type or expression result, not an assertion of an external FB pin declaration. External FB declarations and physical I/O polarity are not verified.", ""]
    for section,name,pins in calls:
        suffix=""
        if name=="FN_ValidateMVLimits":suffix=" (CH1)" if any(v=="ctlp_MV1_L" for _,_,v in pins) else " (CH2)"
        if name=="FN_outPWM_K":suffix=" (CH1)" if any(v=="ctlp_MV1" for _,_,v in pins) else " (CH2)"
        md += [f"## L05-{section} — {name}{suffix}", "", f"Layer: {LABELS.get(name,'L04')}; Type: `{TYPE[name]}`", "",
               "| Pin | ST binding | L05 argument / destination | Binding type |", "|---|---|---|---|"]
        md += [f"| `{pin}` | `{op}` | `{val}` | `{bound_type(val)}` |" for pin,op,val in pins]
        md += [""]
    return {DIAGRAM:xml,PINMAP:"\n".join(md)+"\n"}

if __name__=="__main__":
    for path,value in create().items():
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8")!=value:
                raise SystemExit(f"Outdated generated file: {path}")
        else:
            path.write_text(value,encoding="utf-8")
        print(path.relative_to(ROOT))
