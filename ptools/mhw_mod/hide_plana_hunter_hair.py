"""Hide the legacy hunter hair105 independently of Plana's own hair."""
import bpy,sys,os,shutil
sys.path.insert(0,os.path.dirname(__file__))
import write_back as wb
import write_back_alice as support
def main():
    bpy.ops.preferences.addon_enable(module='MHW_Model_Editor')
    bpy.context.preferences.addons['MHW_Model_Editor'].preferences.showConsole=False
    rel=os.path.join('pl','hair','hair105','mod','hair105.mod3')
    src=os.path.join(r'D:\mhw_huasheng\old_machine\vanilla',rel)
    bpy.ops.mhw_mod3.import_mhw_mod3(directory=os.path.dirname(src)+os.sep,files=[{'name':os.path.basename(src)}],clearScene=True,loadMaterials=False,loadMrl3Data=False,loadPhysics=False,importAllLODs=True)
    objects=list(bpy.context.scene.objects)
    col=wb.mod3_collection(objects)
    for obj in objects:
        if obj.type!='MESH': continue
        for v in obj.data.vertices: v.co=(0,0,0)
        obj.vertex_groups.clear()
        wb.rigid_bind(obj,list(range(len(obj.data.vertices))),'MhBone_004')
    dest=os.path.join(r'C:\modemake\mhw_plana\run_20261028\mod\nativePC',rel)
    assert support.export_try(col,dest)
    checked=wb.import_mod3(dest,clear=True)
    meshes=[o for o in checked if o.type=='MESH']
    assert meshes, 'Hair export has no meshes'
    for obj in meshes:
        assert all(v.co.length < 1e-6 for v in obj.data.vertices), obj.name
        for v in obj.data.vertices:
            assert len(v.groups)==1
            assert obj.vertex_groups[v.groups[0].group].name=='MhBone_004'
    game=os.path.join(r'G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC',rel)
    os.makedirs(os.path.dirname(game),exist_ok=True)
    shutil.copy2(dest,game)
    print('HUNTER HAIR105 HIDDEN',flush=True)
if __name__=='__main__': main()
