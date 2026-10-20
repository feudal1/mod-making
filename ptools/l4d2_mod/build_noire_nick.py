"""Replace Nick with Noire's untransformed PMX.

The download has two files. ``noire.pmx`` is the human form. ``black heart.pmx``
is the HDD form and is not packed. Noire's extra spine ``上半身2`` sits under
the shoulder parent ``上半身３``, so those map to Spine1 and Spine4.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd


PMX = Path(r"E:\edge下载\诺瓦露_by_铃木遥_Suzuki_afb95a126f3995382d9e6c3796030b4f\诺瓦露\noire.pmx")
WORK = Path(r"C:\modemake\l4d2_noire")
EXTRACT = WORK / "extract"


def prepare_references() -> None:
    body_mdl = EXTRACT / "models" / "survivors" / "survivor_gambler.mdl"
    arms_mdl = EXTRACT / "models" / "weapons" / "arms" / "v_arms_gambler_new.mdl"
    if not body_mdl.is_file() or not arms_mdl.is_file():
        raise FileNotFoundError("Nick models are not extracted; run the VPK extract first")
    body_smd = WORK / "decompile" / "survivor_gambler_ref.smd"
    arms_smd = WORK / "decompile_arms" / "v_arms_gambler_new.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    write_reference_smd(arms_mdl, arms_smd)
    physics = WORK / "decompile" / "survivor_gambler_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, WORK / "decompile" / "survivor_gambler.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, WORK / "decompile_arms" / "v_arms_gambler_new.qc", write_reference_smd(arms_mdl, arms_smd), arms_smd.name)
    print("collision boxes", boxes)


def build() -> None:
    prepare_references()
    # build_si_producer.ACTIVE is the module global main() reads.
    import ptools.l4d2_mod.build_si_producer as builder

    builder.ACTIVE = Build(
        pmx=PMX,
        work=WORK,
        mat="noire",
        body_ref="survivor_gambler_ref.smd",
        body_qc="survivor_gambler.qc",
        body_smd="si.smd",
        body_label="gambler",
        arms_ref="v_arms_gambler_new.smd",
        arms_qc="v_arms_gambler_new.qc",
        arms_smd="noire_arms.smd",
        arms_studio_from="v_arms_gambler_new.smd",
        compiled_body="models/survivors/survivor_gambler",
        compiled_arms="models/weapons/arms/v_arms_gambler_new",
        includes=(
            "models/survivors/anim_gambler.mdl",
            "models/survivors/anim_gambler.ani",
            "models/survivors/gestures_gambler.mdl",
            "models/survivors/gestures_gambler.ani",
        ),
        addon_name="noire_nick.vpk",
        addon_title="Noire",
        addon_description="Replace Nick with untransformed Noire",
        older=(),
        scrub_face=False,
        alpha_policy="cutout",
        bone_overrides={
            "上半身2": "ValveBiped.Bip01_Spine1",
            "上半身３": "ValveBiped.Bip01_Spine4",
        },
    )
    main()


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
