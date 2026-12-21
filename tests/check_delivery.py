"""Exercise full BGEO verification and block altered path, UV, groups and range."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.houdini.delivery import verify_sequence


assert not hou.isUIAvailable()
hou.hda.installFile(Path(sys.argv[1]).resolve().as_posix())
q = hou.node("/obj").createNode("geo")
source = q.createNode("python")
source.parm("python").set("""
import hou
g=hou.pwd().geometry()
g.clear()
g.addAttrib(hou.attribType.Vertex,'uv',(0.,0.,0.))
g.addAttrib(hou.attribType.Prim,'path','')
button=g.createPrimGroup('button')
for i,name in enumerate(('shirt','button')):
    f=g.createPolygon()
    for x,y in ((0.,0.),(1.,0.),(0.,1.)):
        p=g.createPoint()
        p.setPosition((.1*x,.1*y,1.+i+.01*hou.frame()))
        f.addVertex(p).setAttribValue("uv",(x,y,0.))
    f.setAttribValue('path','/outfit/'+name)
    if i:button.add(f)
""")
body = q.createNode("box")
check = q.createNode("aic::cloth_inspect_bilingual::0.2", exact_type_name=True)
check.setInput(0, source)
check.setInput(1, body)
check.setParms(dict(first=1, last=2, steps=2))
check.hdaModule().review_scan(check)


with TemporaryDirectory() as folder:
    base = Path(folder) / "output"

    def verify(write=False):
        return verify_sequence(check, base, ["button"], write=write)

    def reject():
        try:
            verify()
        except ValueError:
            return
        raise AssertionError("Damaged delivery accepted")

    result = verify(True)
    assert verify() == result and result["times"] == [1.0, 1.5, 2.0]
    file = base / "sample_000001.bgeo.sc"
    for mutate in (
        lambda g: g.prim(1).setAttribValue("path", "/changed"),
        lambda g: g.prim(0).vertices()[0].setAttribValue("uv", (0.1, 0.0, 0.0)),
        lambda g: g.findPrimGroup("button").destroy(),
        lambda g: g.point(0).setPosition((1.0, 2.0, 3.0)),
    ):
        g = hou.Geometry()
        g.merge(check.geometryAtFrame(1.5))
        mutate(g)
        g.saveToFile(file.as_posix())
        reject()
    file.rename(base / "unexpected.bgeo.sc")
    reject()
print("Readback range, topology, path, UV and fastener validation passed")
