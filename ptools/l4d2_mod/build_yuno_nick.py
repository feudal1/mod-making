"""Replace Nick with the retopologized Wuthering Waves Yuno PMX.

Spine chain is 上半身 -> 上半身3 -> 上半身2 -> 首. Map the extra
上半身3 onto Spine1; 上半身2 already lands on Spine4. Emotion cards
and cheek/eye-shine overlays are not part of the game mesh.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd


PMX = Path(
    r"C:\Users\chen\Downloads\小尤诺（修模绑骨后）_by_鸣潮_3a6d0ca22cf87873c81568653b3a38ae\鸣潮_小尤诺.pmx"
)
WORK = Path(r"C:\modemake\l4d2_yuno")
EXTRACT = WORK / "extract"
VANILLA = Path(r"C:\modemake\l4d2_nick\extract")


def prepare_references() -> None:
    for relative in (
        Path("models/survivors/survivor_gambler.mdl"),
        Path("models/weapons/arms/v_arms_gambler_new.mdl"),
    ):
        dest = EXTRACT / relative
        if dest.is_file():
            continue
        source = VANILLA / relative
        if not source.is_file():
            raise FileNotFoundError(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    body_mdl = EXTRACT / "models" / "survivors" / "survivor_gambler.mdl"
    arms_mdl = EXTRACT / "models" / "weapons" / "arms" / "v_arms_gambler_new.mdl"
    body_smd = WORK / "decompile" / "survivor_gambler_ref.smd"
    arms_smd = WORK / "decompile_arms" / "v_arms_gambler_new.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    arms_bones = write_reference_smd(arms_mdl, arms_smd)
    physics = WORK / "decompile" / "survivor_gambler_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, WORK / "decompile" / "survivor_gambler.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, WORK / "decompile_arms" / "v_arms_gambler_new.qc", arms_bones, arms_smd.name)
    print("collision boxes", boxes)


def build() -> None:
    prepare_references()
    import ptools.l4d2_mod.build_si_producer as builder

    builder.ACTIVE = Build(
        pmx=PMX,
        work=WORK,
        mat="yuno",
        body_ref="survivor_gambler_ref.smd",
        body_qc="survivor_gambler.qc",
        body_smd="si.smd",
        body_label="gambler",
        arms_ref="v_arms_gambler_new.smd",
        arms_qc="v_arms_gambler_new.qc",
        arms_smd="yuno_arms.smd",
        arms_studio_from="v_arms_gambler_new.smd",
        compiled_body="models/survivors/survivor_gambler",
        compiled_arms="models/weapons/arms/v_arms_gambler_new",
        includes=(
            "models/survivors/anim_gambler.mdl",
            "models/survivors/anim_gambler.ani",
            "models/survivors/gestures_gambler.mdl",
            "models/survivors/gestures_gambler.ani",
        ),
        addon_name="yuno_nick.vpk",
        addon_title="Yuno",
        addon_description="Replace Nick with Wuthering Waves Yuno",
        older=("misaki_nick.vpk", "noire_nick.vpk"),
        scrub_face=False,
        alpha_policy="cutout",
        bone_overrides={
            "上半身3": "ValveBiped.Bip01_Spine1",
        },
        skip_materials=("emo1", "emo3", "Cheek", "eyehi", "eye hi2"),
        height_from_model=True,
    )
    main()


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
