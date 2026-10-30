"""Fit Luokexi onto Nick, Ellis, and Coach and merge them into the Rochelle addon.

Each survivor keeps their own skeleton and animation set. The mesh is bound
again per bind pose, so Rochelle's compiled model is not copied onto the others.
The existing pistol replacement stays in the same VPK.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ptools.l4d2_mod.build_luokexi_rochelle import PMX
from ptools.l4d2_mod.build_si_producer import GAME, Build, main
from ptools.l4d2_mod.mdl_ref import write_arms_qc, write_body_qc, write_joint_boxes, write_reference_smd
from ptools.l4d2_mod.vpk import VPKArchive


UPDATE_VPK = GAME.parent / "update" / "pak01_dir.vpk"
DESCRIPTION = "Replace Nick, Rochelle, Coach and Ellis with Luokexi"
OLDER = (
    "si_rochelle.vpk",
    "youhu_rochelle.vpk",
    "suoming_rochelle.vpk",
    "cat_producer.vpk",
    "noire_nick.vpk",
    "yuno_nick.vpk",
    "misaki_nick.vpk",
    "rococo_ellis.vpk",
    "aemis_coach.vpk",
)
SLOTS = (
    {
        "who": "nick",
        "body": "survivor_gambler",
        "arms": "v_arms_gambler_new",
        "label": "gambler",
        "anim": "gambler",
    },
    {
        "who": "ellis",
        "body": "survivor_mechanic",
        "arms": "v_arms_mechanic_new",
        "label": "mechanic",
        "anim": "mechanic",
    },
    {
        "who": "coach",
        "body": "survivor_coach",
        "arms": "v_arms_coach_new",
        "label": "coach",
        "anim": "coach",
    },
)


def prepare_references(work: Path, body: str, arms: str) -> None:
    extract = work / "extract"
    archive = None
    by_name = None
    for relative in (
        Path("models/survivors") / f"{body}.mdl",
        Path("models/weapons/arms") / f"{arms}.mdl",
    ):
        dest = extract / relative
        if dest.is_file():
            continue
        if archive is None:
            archive = VPKArchive(UPDATE_VPK)
            by_name = {item.name.lower(): item for item in archive.files}
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive.extract(by_name[relative.as_posix().lower()]))
        print("extracted", relative.as_posix())
    body_mdl = extract / "models" / "survivors" / f"{body}.mdl"
    arms_mdl = extract / "models" / "weapons" / "arms" / f"{arms}.mdl"
    body_smd = work / "decompile" / f"{body}_ref.smd"
    arms_smd = work / "decompile_arms" / f"{arms}.smd"
    body_bones = write_reference_smd(body_mdl, body_smd)
    arms_bones = write_reference_smd(arms_mdl, arms_smd)
    physics = work / "decompile" / f"{body}_physics.smd"
    boxes = write_joint_boxes(body_smd, physics)
    write_body_qc(body_mdl, work / "decompile" / f"{body}.qc", physics.name, body_bones)
    write_arms_qc(arms_mdl, work / "decompile_arms" / f"{arms}.qc", arms_bones, arms_smd.name)
    print("collision boxes", boxes)


def build_slot(slot: dict) -> None:
    work = Path(r"C:\modemake\l4d2_luokexi") / slot["who"]
    prepare_references(work, slot["body"], slot["arms"])
    import ptools.l4d2_mod.build_si_producer as builder

    anim = slot["anim"]
    builder.ACTIVE = Build(
        pmx=PMX,
        work=work,
        mat="luokexi",
        body_ref=f"{slot['body']}_ref.smd",
        body_qc=f"{slot['body']}.qc",
        body_smd="si.smd",
        body_label=slot["label"],
        arms_ref=f"{slot['arms']}.smd",
        arms_qc=f"{slot['arms']}.qc",
        arms_smd="luokexi_arms.smd",
        arms_studio_from=f"{slot['arms']}.smd",
        compiled_body=f"models/survivors/{slot['body']}",
        compiled_arms=f"models/weapons/arms/{slot['arms']}",
        includes=(
            f"models/survivors/anim_{anim}.mdl",
            f"models/survivors/anim_{anim}.ani",
            f"models/survivors/gestures_{anim}.mdl",
            f"models/survivors/gestures_{anim}.ani",
        ),
        addon_name="luokexi_rochelle.vpk",
        addon_title="Luokexi",
        addon_description=DESCRIPTION,
        older=OLDER,
        scrub_face=False,
        alpha_policy="cutout",
        skip_materials=("肌+", "发+", "衣2肌+", "发饰+", "鞋金属+", "体金属+", "目光", "目光2", "目光彩", "镜片"),
        height_from_model=True,
        merge_existing=True,
    )
    print("slot", slot["who"])
    main()


def build() -> None:
    for slot in SLOTS:
        build_slot(slot)


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
