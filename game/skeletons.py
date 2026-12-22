# Ballast 1.0.0
"""Joint positions of the two bodies in their rest pose (metres, facing +y). Shared by the modelling tool and the animation."""


def mirror(d):
    o = {}
    for k, v in d.items():
        if k.endswith("L"): o[k] = v; o[k[:-1] + "R"] = ((-v[0][0], v[0][1], v[0][2]), v[1][:-1] + "R" if v[1].endswith("L") else v[1])
        else: o[k] = v
    return o


TENANT = {  # bone: (joint, parent)
    "hips": ((0, 0, 1.36), ""), "spine1": ((0, -.01, 1.52), "hips"), "spine2": ((0, 0, 1.74), "spine1"), "chest": ((0, .02, 1.96), "spine2"),
    "neck": ((0, .0, 2.24), "chest"), "neck2": ((0, .05, 2.40), "neck"), "head": ((0, .10, 2.54), "neck2")}
TENANT.update({"petalUL": ((-.03, .13, 2.58), "head"), "petalUR": ((.03, .13, 2.58), "head"), "petalDL": ((-.03, .13, 2.50), "head"), "petalDR": ((.03, .13, 2.50), "head")})
TENANT.update(mirror({
    "clavL": ((-.06, .02, 2.12), "chest"), "armL": ((-.25, .0, 2.10), "clavL"), "foreL": ((-.50, -.05, 1.56), "armL"), "handL": ((-.70, .05, .95), "foreL"),
    "f1L": ((-.70, .11, .80), "handL"), "g1L": ((-.71, .16, .62), "f1L"), "f2L": ((-.75, .07, .78), "handL"), "g2L": ((-.79, .10, .58), "f2L"),
    "f3L": ((-.75, .01, .80), "handL"), "g3L": ((-.80, .0, .61), "f3L"), "thL": ((-.66, .10, .90), "handL"),
    "legL": ((-.12, 0, 1.32), "hips"), "shinL": ((-.17, .12, .77), "legL"), "footL": ((-.15, -.12, .22), "shinL"), "toeL": ((-.16, .06, .05), "footL")}))
TENANT_ENDS = mirror({"g1L": ((-.71, .17, .40), ""), "g2L": ((-.81, .09, .34), ""), "g3L": ((-.83, -.02, .40), ""), "thL": ((-.60, .20, .76), ""), "toeL": ((-.17, .25, .02), "")})

CREW = {"hips": ((0, 0, .96), ""), "spine": ((0, -.01, 1.12), "hips"), "chest": ((0, 0, 1.30), "spine"), "neck": ((0, .0, 1.50), "chest"), "head": ((0, .02, 1.60), "neck")}
CREW.update(mirror({
    "clavL": ((-.04, .0, 1.45), "chest"), "armL": ((-.19, .0, 1.43), "clavL"), "foreL": ((-.36, -.03, 1.20), "armL"), "handL": ((-.50, .04, .99), "foreL"),
    "legL": ((-.10, 0, .93), "hips"), "shinL": ((-.11, .02, .50), "legL"), "footL": ((-.11, -.03, .09), "shinL"), "toeL": ((-.12, .10, .04), "footL")}))
CREW_ENDS = mirror({"handL": ((-.57, .08, .88), ""), "toeL": ((-.12, .20, .03), ""), "head": ((0, .02, 1.78), "")})
