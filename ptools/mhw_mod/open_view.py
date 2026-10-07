"""Open the exported Agent body in the GUI. This is the mesh the game loads.

  blender --factory-startup --python open_view.py
"""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    bpy.context.preferences.view.show_splash = False

    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(MOD3) + os.sep,
        files=[{"name": os.path.basename(MOD3)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    mesh = max((o for o in created if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    arm = next(o for o in created if o.type == "ARMATURE")
    mesh.name = "导出的身体"
    arm.name = "猎人骨骼"
    arm.data.display_type = "OCTAHEDRAL"
    arm.show_in_front = True

    def show():
        wins = list(bpy.context.window_manager.windows)
        if len(wins) > 1:
            with bpy.context.temp_override(window=wins[-1]):
                bpy.ops.wm.window_close()
        coords = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
        center = sum(coords, Vector()) / len(coords)
        span = max((max(c[i] for c in coords) - min(c[i] for c in coords)) for i in range(3))
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                space = area.spaces.active
                space.shading.type = "SOLID"
                space.overlay.show_bones = True
                region = next(r for r in area.regions if r.type == "WINDOW")
                with bpy.context.temp_override(window=window, area=area, region=region):
                    bpy.ops.view3d.view_axis(type="FRONT")
                space.region_3d.view_location = center + Vector((0.0, 0.0, -0.55))
                space.region_3d.view_distance = span * 0.85
                return None
        return None

    bpy.app.timers.register(show, first_interval=0.6)


if __name__ == "__main__":
    main()
