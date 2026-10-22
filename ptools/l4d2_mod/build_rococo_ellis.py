"""Replace Ellis with the retopologized Wuthering Waves Rococo PMX.

Spine chain is 上半身 -> 上半身3 -> 上半身2 -> 首. Map the extra
上半身3 onto Spine1; 上半身2 already lands on Spine4. Emotion cards,
cheek blush, and eye-shine cards are not part of the game mesh.
Height stays on the PMX, and the Ellis skeleton moves to that body.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import GAME, Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd
from ptools.l4d2_mod.vpk import VPKArchive


PMX = Path(
    r"C:\Users\chen\Downloads\洛可可（修模绑骨后）_by_鸣潮_edd58609ba78e58a1800015b2f13f215\鸣潮_洛可可1.02.pmx"
)
WORK = Path(r"C:\modemake\l4d2_rococo")
EXTRACT = WORK / "extract"
UPDATE_VPK = GAME.parent / "update" / "pak01_dir.vpk"
REFERENCES = (
    Path("models/survivors/survivor_mechanic.mdl"),
    Path("models/weapons/arms/v_arms_mechanic_new.mdl"),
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
    body_mdl = EXTRACT / "models" / "survivors" / "survivor_mechanic.mdl"
    arms_mdl = EXTRACT / "models" / "weapons" / "arms" / "v_arms_mechanic_new.mdl"
    body_smd = WORK / "decompile" / "survivor_mechanic_ref.smd"
    arms_smd = WORK / "decompile_arms" / "v_arms_mechanic_new.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    arms_bones = write_reference_smd(arms_mdl, arms_smd)
    physics = WORK / "decompile" / "survivor_mechanic_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, WORK / "decompile" / "survivor_mechanic.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, WORK / "decompile_arms" / "v_arms_mechanic_new.qc", arms_bones, arms_smd.name)
    print("collision boxes", boxes)


def build() -> None:
    prepare_references()
    import ptools.l4d2_mod.build_si_producer as builder

    builder.ACTIVE = Build(
        pmx=PMX,
        work=WORK,
        mat="rococo",
        body_ref="survivor_mechanic_ref.smd",
        body_qc="survivor_mechanic.qc",
        body_smd="si.smd",
        body_label="mechanic",
        arms_ref="v_arms_mechanic_new.smd",
        arms_qc="v_arms_mechanic_new.qc",
        arms_smd="rococo_arms.smd",
        arms_studio_from="v_arms_mechanic_new.smd",
        compiled_body="models/survivors/survivor_mechanic",
        compiled_arms="models/weapons/arms/v_arms_mechanic_new",
        includes=(
            "models/survivors/anim_mechanic.mdl",
            "models/survivors/anim_mechanic.ani",
            "models/survivors/gestures_mechanic.mdl",
            "models/survivors/gestures_mechanic.ani",
        ),
        addon_name="rococo_ellis.vpk",
        addon_title="Rococo",
        addon_description="Replace Ellis with Wuthering Waves Rococo",
        older=(),
        scrub_face=False,
        alpha_policy="cutout",
        bone_overrides={
            "上半身3": "ValveBiped.Bip01_Spine1",
        },
        skip_materials=("emo", "emo3", "Cheek", "hi", "星", "heart", "MI_Hair+", "MI_Bangs+"),
        height_from_model=True,
        vertex_budget=27000,
        decimate_group="cloth",
    )
    main()


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
