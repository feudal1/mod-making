"""1.8 m blue lightsaber replacing Hunter's Knife I (bs_one001)."""
import os, sys, math, shutil, json
import bpy
sys.path.insert(0, os.path.dirname(__file__))
import write_back as wb
import write_back_alice as support
from MHW_Model_Editor.addons.MHW_Model_Editor.modules.mrl3.file_mrl3 import readMrl3File, writeMrl3File
ROOT = r'C:\modemake\mhw_lightsaber'
SRC = r'C:\modemake\mhw_lightsaber\vanilla\wp\one\bs_one001\mod'
OUT = os.path.join(ROOT, 'mod', 'nativePC', 'wp', 'one', 'bs_one001', 'mod')
GAME = r'G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC\wp\one\bs_one001\mod'
def main():
    bpy.ops.preferences.addon_enable(module='MHW_Model_Editor')
    bpy.context.preferences.addons['MHW_Model_Editor'].preferences.showConsole = False
    objects = wb.import_mod3(os.path.join(SRC,'bs_one001.mod3'), clear=True)
    col = wb.mod3_collection(objects)
    arm = next(o for o in objects if o.type == 'ARMATURE')
    original = wb.primary_mesh([o for o in objects if o.type == 'MESH'])
    parts=[]
    def cylinder(label, radius, start, end, tile):
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=end-start, location=(0,(start+end)/2,0), rotation=(math.pi/2,0,0))
        obj=bpy.context.object
        obj.name=label
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for uv in obj.data.uv_layers.active.data: uv.uv=((tile+0.5)/4,0.5)
        for p in obj.data.polygons: p.use_smooth=True
        parts.append(obj)
    cylinder('grip',.024,-.155,.065,0)
    cylinder('pommel',.030,.065,.080,1)
    cylinder('emitter',.038,-.200,-.155,1)
    for i in range(7):
        y=-.14+i*.028
        cylinder('grip_ring',.027,y,y+.007,1)
    cylinder('blue_white_blade',.018,-1.720,-.200,2)
    # Replace the draft primitives with evaluated geometry from the user's blend.
    for obj in parts: bpy.data.objects.remove(obj,do_unlink=True)
    parts=[]
    data=json.load(open(os.path.join(ROOT,'source_geometry.json'),encoding='utf-8'))
    coordinates=[v for part in data for v in part['verts']]
    low=min(v[2] for v in coordinates)
    high=max(v[2] for v in coordinates)
    # The source holds its blade upright in world Z. Map that axis to weapon -Y.
    scale=1.8/(high-low)
    palette=[]
    for part in data:
        geometry=bpy.data.meshes.new(part['name'])
        geometry.from_pydata([(v[0]*scale, .08-(v[2]-low)*scale,v[1]*scale) for v in part['verts']],[],part['faces'])
        obj=bpy.data.objects.new(part['name'],geometry)
        bpy.context.scene.collection.objects.link(obj)
        uv=geometry.uv_layers.new(name='UVMap0')
        for polygon,mi in zip(geometry.polygons,part['materials']):
            color=part['colors'][mi]
            key=(tuple(color),part['emit'][mi])
            if key not in palette: palette.append(key)
            tile=palette.index(key)
            for li in polygon.loop_indices: uv.data[li].uv=((tile+.5)/16,.5)
        parts.append(obj)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in parts: obj.select_set(True)
    bpy.context.view_layer.objects.active=parts[0]
    bpy.ops.object.join()
    mesh=bpy.context.object
    wb.stamp_mesh(mesh,original)
    wb.rigid_bind(mesh,list(range(len(mesh.data.vertices))),'MhBone_001')
    for c in list(mesh.users_collection): c.objects.unlink(mesh)
    col.objects.link(mesh)
    mesh.modifiers.new('Armature','ARMATURE').object=arm
    for obj in objects:
        if obj.type=='MESH': bpy.data.objects.remove(obj,do_unlink=True)
    length=max(v.co.y for v in mesh.data.vertices)-min(v.co.y for v in mesh.data.vertices)
    assert abs(length-1.8)<.00001,length
    os.makedirs(OUT,exist_ok=True)
    assert len(palette)<=16
    for suffix in ('BML','EM'):
        colors=[list(color) if suffix=='BML' or emit else [0,0,0,1] for color,emit in palette]
        colors += [[0,0,0,1]]*(16-len(colors))
        img=bpy.data.images.new('saber_'+suffix,256,16,alpha=True)
        img.pixels[:]=[c for y in range(16) for x in range(256) for c in colors[x//16]]
        wb.atlas_to_tex(img,os.path.join(OUT,'plana_saber_'+suffix+'.tex'))
        if suffix=='BML': albedo=img
    support.write_solid_tex(os.path.join(OUT,'plana_saber_NM.tex'),(128,128,255,255),7)
    support.write_solid_tex(os.path.join(OUT,'plana_saber_RMT.tex'),(180,0,0,255),7)
    support.write_solid_tex(os.path.join(OUT,'plana_saber_XM.tex'),(0,0,0,255),7)
    material=readMrl3File(os.path.join(SRC,'bs_one001.mrl3'))
    material.parser()
    for mat in material.materialList:
        for resource in mat.resourceDict.values():
            if isinstance(resource['value'],str):
                resource['value']=resource['value'].replace('bs_one001_', 'plana_saber_')
    for mat in material.materialList:
        if mat.matInfo.materialName!='Ch_Wp_Mt__2': continue
        for resource in mat.resourceDict.values():
            if resource['name']=='tEmissiveMap__disclosure': resource['value']=chr(92).join(['wp','one','bs_one001','mod','plana_saber_EM'])
            for name,prop in resource.get('prop',{}).items():
                if name=='fEmissiveMapFactor__uiColor': prop[0]=[8.,8.,8.]
                if name=='fMetalic__uiUNorm': prop[0]=0.
    material.textureDict = {path:i for i,path in enumerate(material.textureList)}
    for mat in material.materialList:
        for resource in mat.resourceDict.values():
            if isinstance(resource['value'],str):
                path=resource['value']
                if path not in material.textureDict: material.textureDict[path]=len(material.textureDict)
                resource['value']=material.textureDict[path]+1
            if 'prop' in resource:
                for name, prop in resource['prop'].items():
                    if name.endswith('__uiColor') and prop[1]=='float[3]': prop[0]=list(prop[0])+[1.]
                resource['props']=resource['prop']
    material.writeResourceBuffers()
    writeMrl3File(material,os.path.join(OUT,'bs_one001.mrl3'))
    assert support.export_try(col,os.path.join(OUT,'bs_one001.mod3'))
    # Read the exported model, including its final bone binding.
    imported=wb.import_mod3(os.path.join(OUT,'bs_one001.mod3'),clear=True)
    verts=[v for o in imported if o.type=='MESH' for v in o.data.vertices]
    assert abs(max(v.co.y for v in verts)-min(v.co.y for v in verts)-1.8)<.0001
    for obj in imported:
        if obj.type!='MESH': continue
        for v in obj.data.vertices:
            assert len(v.groups)==1 and obj.vertex_groups[v.groups[0].group].name=='MhBone_001'
    os.makedirs(GAME,exist_ok=True)
    # Shield references the original shared textures; keep those vanilla.
    for name in os.listdir(SRC):
        if name.endswith('.tex') or name.startswith('bs_sld001.'):
            shutil.copy2(os.path.join(SRC,name),os.path.join(OUT,name))
    for name in os.listdir(OUT): shutil.copy2(os.path.join(OUT,name),os.path.join(GAME,name))
    print('LIGHTSABER VERIFIED AND INSTALLED length=1.800m bone=MhBone_001',flush=True)
if __name__=='__main__': main()


