"""Replace Coach with the retopologized Wuthering Waves child Aemis PMX.

Spine chain is 上半身 -> 上半身3 -> 上半身2 -> 首. Map the extra
上半身3 onto Spine1; 上半身2 already lands on Spine4. Emotion cards
and cheek overlays are not part of the game mesh. Height stays on the
PMX, and the Coach skeleton moves to that body.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import GAME, Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd
from ptools.l4d2_mod.vpk import VPKArchive


PMX = Path(
    r"C:\Users\chen\Downloads\爱弥斯-童年（修模绑骨后）_by_鸣潮_85bcf095d5df41aa16d36ee4b9a59aa9\鸣潮_小爱弥斯.pmx"
)
WORK = Path(r"C:\modemake\l4d2_aemis")
EXTRACT = WORK / "extract"
UPDATE_VPK = GAME.parent / "update" / "pak01_dir.vpk"
REFERENCES = (
    Path("models/survivors/survivor_coach.mdl"),
    Path("models/weapons/arms/v_arms_coach_new.mdl"),
)


def prepare_references() -> None:
    archive = None
    by_name = None
    for relative in REFERENCES:
        dest = EXTRACT / relative
        if dest.is_file():
            continue
        if archive is None:
            archive = VPKArchive(UPDATE_VPK)
            by_name = {item.name.lower(): item for item in archive.files}
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive.extract(by_name[relative.as_posix().lower()]))
        print("extracted", relative.as_posix())
    body_mdl = EXTRACT / "models" / "survivors" / "survivor_coach.mdl"
    arms_mdl = EXTRACT / "models" / "weapons" / "arms" / "v_arms_coach_new.mdl"
    body_smd = WORK / "decompile" / "survivor_coach_ref.smd"
    arms_smd = WORK / "decompile_arms" / "v_arms_coach_new.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    arms_bones = write_reference_smd(arms_mdl, arms_smd)
    physics = WORK / "decompile" / "survivor_coach_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, WORK / "decompile" / "survivor_coach.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, WORK / "decompile_arms" / "v_arms_coach_new.qc", arms_bones, arms_smd.name)
    print("collision boxes", boxes)


def build() -> None:
    prepare_references()
    import ptools.l4d2_mod.build_si_producer as builder

    builder.ACTIVE = Build(
        pmx=PMX,
        work=WORK,
        mat="aemis",
        body_ref="survivor_coach_ref.smd",
        body_qc="survivor_coach.qc",
        body_smd="si.smd",
        body_label="coach",
        arms_ref="v_arms_coach_new.smd",
        arms_qc="v_arms_coach_new.qc",
        arms_smd="aemis_arms.smd",
        arms_studio_from="v_arms_coach_new.smd",
        compiled_body="models/survivors/survivor_coach",
        compiled_arms="models/weapons/arms/v_arms_coach_new",
        includes=(
            "models/survivors/anim_coach.mdl",
            "models/survivors/anim_coach.ani",
            "models/survivors/gestures_coach.mdl",
            "models/survivors/gestures_coach.ani",
        ),
        addon_name="aemis_coach.vpk",
        addon_title="Aemis",
        addon_description="Replace Coach with Wuthering Waves child Aemis",
        older=(),
        scrub_face=False,
        alpha_policy="cutout",
        bone_overrides={
            "上半身3": "ValveBiped.Bip01_Spine1",
        },
        skip_materials=("emo1", "Cheek", "MI_Hair+"),
        height_from_model=True,
    )
    main()


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
