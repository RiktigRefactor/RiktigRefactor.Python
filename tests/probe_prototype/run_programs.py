import sys,os,shlex,json,re,tempfile
from pathlib import Path
# riktig in process; prints json name->[code,out]
from riktigrefactor import cli
import io,contextlib
v=sys.argv[1]; res={}
tmp=tempfile.mkdtemp(); w=Path(tmp,"program"); w.mkdir()
for block in open(Path(__file__).with_name("programs.txt"),encoding="utf-8").read().split("### ")[1:]:
    head,body=block.split("\n",1); name,cmd=head.split(" | ",1)
    for f in w.iterdir(): f.unlink()
    parts=re.split(r"^--- (.*)\n",body,flags=re.M); (w/"main.py").write_text(parts[0],encoding="utf-8")
    for n,t in zip(parts[1::2],parts[2::2]): (w/n).write_text(t,encoding="utf-8")
    a=shlex.split(cmd); a=[a[0],"--workspace",str(w),"--python",v,"--experimental"]+([] if "--file" in a else ["--file","main.py"])+a[1:]
    o=io.StringIO(); e=io.StringIO()
    with contextlib.redirect_stdout(o),contextlib.redirect_stderr(e):
        try: c=cli.main(a)
        except SystemExit as x: c="exit %s"%x.code
    res[name]=[c,(o.getvalue() if c==0 else "")+"".join(e.getvalue().splitlines(True)[-1 if c not in(0,1) else 0:]).replace(tmp,"")]
json.dump(res,open(sys.argv[2],"w"))
