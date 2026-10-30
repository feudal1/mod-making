"""Replace Rochelle with the Luokexi PMX.

Spine chain is 上半身 -> 上半身1 -> 上半身2 -> 首, which already matches
the default Spine / Spine1 / Spine4 map. Highlight shells and the untextured
lens cards are not part of the game mesh. Height stays on the PMX.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import GAME, Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd
from ptools.l4d2_mod.vpk import VPKArchive


PMX = Path(
    r"E:\edge下载\洛克茜_by_杏子酱Kyouko_48c1a49c09195cbd39b3c872ad2c96bb\洛克茜.pmx"
)
WORK = Path(r"C:\modemake\l4d2_luokexi")
EXTRACT = WORK / "extract"
UPDATE_VPK = GAME.parent / "update" / "pak01_dir.vpk"
REFERENCES = (
    Path("models/survivors/survivor_producer.mdl"),
    Path("models/weapons/arms/v_arms_producer_new.mdl"),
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
    body_mdl = EXTRACT / "models" / "survivors" / "survivor_producer.mdl"
    arms_mdl = EXTRACT / "models" / "weapons" / "arms" / "v_arms_producer_new.mdl"
    body_smd = WORK / "decompile" / "survivor_producer_ref.smd"
    arms_smd = WORK / "decompile_arms" / "v_arms_producer_new.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    arms_bones = write_reference_smd(arms_mdl, arms_smd)
    physics = WORK / "decompile" / "survivor_producer_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, WORK / "decompile" / "survivor_producer.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, WORK / "decompile_arms" / "v_arms_producer_new.qc", arms_bones, arms_smd.name)
    print("collision boxes", boxes)


def build() -> None:
    prepare_references()
    import ptools.l4d2_mod.build_si_producer as builder

    builder.ACTIVE = Build(
        pmx=PMX,
        work=WORK,
        mat="luokexi",
        body_ref="survivor_producer_ref.smd",
        body_qc="survivor_producer.qc",
        body_smd="si.smd",
        body_label="producer",
        arms_ref="v_arms_producer_new.smd",
        arms_qc="v_arms_producer_new.qc",
        arms_smd="luokexi_arms.smd",
        arms_studio_from="v_arms_producer_new.smd",
        compiled_body="models/survivors/survivor_producer",
        compiled_arms="models/weapons/arms/v_arms_producer_new",
        includes=(
            "models/survivors/anim_producer.mdl",
            "models/survivors/anim_producer.ani",
            "models/survivors/gestures_producer.mdl",
            "models/survivors/gestures_producer.ani",
        ),
        addon_name="luokexi_rochelle.vpk",
        addon_title="Luokexi",
        addon_description="Replace Nick, Rochelle, Coach and Ellis with Luokexi",
        merge_existing=True,
        older=("si_rochelle.vpk", "youhu_rochelle.vpk", "suoming_rochelle.vpk", "cat_producer.vpk"),
        scrub_face=False,
        alpha_policy="cutout",
        skip_materials=("肌+", "发+", "衣2肌+", "发饰+", "鞋金属+", "体金属+", "目光", "目光2", "目光彩", "镜片"),
        height_from_model=True,
    )
    main()


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
