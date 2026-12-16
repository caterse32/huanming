import bpy, math, sys, os
from mathutils import Vector

# 输出目录：默认跟随本脚本所在目录（从任意路径运行均可）
OUT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
HERO_PNG = os.path.join(OUT_DIR, "归名龛-卡通渲染.png")
CLOSE_PNG = os.path.join(OUT_DIR, "归名龛-卡通特写.png")
SCENE_BLEND = os.path.join(OUT_DIR, "归名龛-卡通场景.blend")

scene = bpy.context.scene

def _auto_beautify(path, style):
    if os.environ.get('AUTO_BEAUTIFY', '1') != '1':
        print('AUTO_BEAUTIFY_SKIPPED', path)
        return
    try:
        import importlib.util
        helper = os.path.join(OUT_DIR, "auto_beautify.py")
        spec = importlib.util.spec_from_file_location("auto_beautify_mod", helper)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.beautify_file(path, path, style=style)
        print('AUTO_BEAUTIFY_APPLIED', path)
    except Exception as e:
        print('AUTO_BEAUTIFY_FAILED', e)


# ================= toon material helpers =================
def get_mat(name):
    mat = bpy.data.materials.get(name)
    if not mat:
        print("MISSING MAT", name)
        return None
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return mat, nt

def mix_rgb(nt, blend, c1, c2, fac=1.0, loc=(0, 0)):
    n = nt.nodes.new('ShaderNodeMixRGB'); n.blend_type = blend; n.location = loc
    n.inputs['Fac'].default_value = fac
    n.inputs['Color1'].default_value = (*c1[:3], 1.0)
    n.inputs['Color2'].default_value = (*c2[:3], 1.0)
    return n

def make_toon(name, shadow, mid, light, rim_color=None, rim_amt=0.45, s1=0.27, s2=0.72,
              fres_lo=0.16, fres_hi=0.27, noise_amt=0.0, noise_scale=7.0):
    got = get_mat(name)
    if not got:
        return
    mat, nt = got
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (620, 0)
    diff = nt.nodes.new('ShaderNodeBsdfDiffuse'); diff.location = (-820, 240)
    diff.inputs['Color'].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new('ShaderNodeShaderToRGB'); s2r.location = (-620, 240)
    nt.links.new(diff.outputs['BSDF'], s2r.inputs['Shader'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.location = (-420, 240)
    el = cr.color_ramp.elements
    el[0].position = 0.0; el[0].color = (*shadow, 1)
    el[1].position = 1.0; el[1].color = (*light, 1)
    def add(pos, col):
        e = el.new(pos); e.color = (*col, 1)
    add(s1 - 0.035, shadow)
    add(s1 + 0.015, mid)
    add(s2 - 0.025, mid)
    add(s2 + 0.025, light)
    nt.links.new(s2r.outputs['Color'], cr.inputs['Fac'])
    color_out = cr.outputs['Color']
    if noise_amt > 0:
        tc = nt.nodes.new('ShaderNodeTexCoord'); tc.location = (-620, 480)
        mp = nt.nodes.new('ShaderNodeMapping'); mp.location = (-440, 480)
        mp.inputs['Scale'].default_value = (1, 1, 1)
        nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
        nz = nt.nodes.new('ShaderNodeTexNoise'); nz.location = (-260, 480)
        nz.inputs['Scale'].default_value = noise_scale; nz.inputs['Detail'].default_value = 4.0
        nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
        ncr = nt.nodes.new('ShaderNodeValToRGB'); ncr.location = (-60, 480)
        e0 = ncr.color_ramp.elements[0]; e1 = ncr.color_ramp.elements[1]
        e0.position = 0.3; e0.color = (1 - noise_amt,) * 3 + (1,)
        e1.position = 0.72; e1.color = (1 + noise_amt,) * 3 + (1,)
        nt.links.new(nz.outputs['Fac'], ncr.inputs['Fac'])
        mt = nt.nodes.new('ShaderNodeMixRGB'); mt.blend_type = 'MULTIPLY'; mt.location = (140, 320)
        mt.inputs['Fac'].default_value = 1.0
        nt.links.new(color_out, mt.inputs['Color1'])
        nt.links.new(ncr.outputs['Color'], mt.inputs['Color2'])
        color_out = mt.outputs['Color']
    if rim_color is not None and rim_amt > 0:
        fr = nt.nodes.new('ShaderNodeFresnel'); fr.location = (-420, 0)
        fr.inputs['IOR'].default_value = 1.55
        rcr = nt.nodes.new('ShaderNodeValToRGB'); rcr.location = (-220, 0)
        r0 = rcr.color_ramp.elements[0]; r1 = rcr.color_ramp.elements[1]
        r0.position = fres_lo; r0.color = (0, 0, 0, 1)
        r1.position = fres_hi; r1.color = (rim_color[0] * rim_amt, rim_color[1] * rim_amt, rim_color[2] * rim_amt, 1)
        nt.links.new(fr.outputs['Fac'], rcr.inputs['Fac'])
        addn = nt.nodes.new('ShaderNodeMixRGB'); addn.blend_type = 'ADD'; addn.location = (340, 220)
        addn.inputs['Fac'].default_value = 1.0
        nt.links.new(color_out, addn.inputs['Color1'])
        nt.links.new(rcr.outputs['Color'], addn.inputs['Color2'])
        color_out = addn.outputs['Color']
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (460, 80)
    em.inputs['Strength'].default_value = 1.0
    nt.links.new(color_out, em.inputs['Color'])
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    mat.use_backface_culling = False

def make_flat_emission(name, color, strength):
    got = get_mat(name)
    if not got:
        return
    mat, nt = got
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (300, 0)
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (0, 0)
    em.inputs['Color'].default_value = (*color, 1)
    em.inputs['Strength'].default_value = strength
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])

def make_flame_shell(name, color, strength, base_alpha=0.34):
    got = get_mat(name)
    if not got:
        return
    mat, nt = got
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (520, 0)
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (-40, 100)
    em.inputs['Color'].default_value = (*color, 1)
    em.inputs['Strength'].default_value = strength
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.location = (-40, -80)
    lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.location = (-520, -120)
    lw.inputs['Blend'].default_value = 0.5
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.location = (-320, -120)
    e0 = cr.color_ramp.elements[0]; e1 = cr.color_ramp.elements[1]
    e0.position = 0.42; e0.color = (base_alpha,) * 3 + (1,)
    e1.position = 0.85; e1.color = (0.78, 0.78, 0.78, 1)
    nt.links.new(lw.outputs['Facing'], cr.inputs['Fac'])
    mixed = nt.nodes.new('ShaderNodeMixShader'); mixed.location = (200, 0)
    nt.links.new(cr.outputs['Color'], mixed.inputs['Fac'])
    nt.links.new(tr.outputs['BSDF'], mixed.inputs[1])
    nt.links.new(em.outputs['Emission'], mixed.inputs[2])
    nt.links.new(mixed.outputs['Shader'], out.inputs['Surface'])
    try: mat.surface_render_method = 'BLENDED'
    except Exception: pass
    try: mat.blend_method = 'BLEND'
    except Exception: pass
    mat.use_backface_culling = False

# palette: cool violet-blue shadows, warm highlights (Genshin-ish key art)
make_toon('stone_base',    (0.20, 0.24, 0.44), (0.64, 0.61, 0.63), (0.90, 0.86, 0.78), rim_color=(1.0, 0.90, 0.72), rim_amt=0.34, noise_amt=0.05, noise_scale=5.0)
make_toon('stone_trim',    (0.21, 0.25, 0.45), (0.68, 0.64, 0.64), (0.94, 0.89, 0.79), rim_color=(1.0, 0.92, 0.76), rim_amt=0.36, noise_amt=0.05, noise_scale=6.0)
make_toon('stone_wall',    (0.17, 0.21, 0.40), (0.52, 0.51, 0.58), (0.78, 0.75, 0.70), rim_color=(0.75, 0.88, 1.0), rim_amt=0.30, noise_amt=0.06, noise_scale=5.0)
make_toon('stone_block_a', (0.19, 0.23, 0.42), (0.58, 0.56, 0.60), (0.84, 0.80, 0.73), rim_color=(1.0, 0.90, 0.72), rim_amt=0.30, noise_amt=0.06, noise_scale=6.0)
make_toon('stone_block_b', (0.15, 0.18, 0.36), (0.47, 0.46, 0.53), (0.72, 0.70, 0.67), rim_color=(0.75, 0.86, 1.0), rim_amt=0.28, noise_amt=0.06, noise_scale=6.0)
make_toon('stone_dark',    (0.10, 0.13, 0.28), (0.32, 0.33, 0.43), (0.52, 0.51, 0.56), rim_color=(0.70, 0.82, 1.0), rim_amt=0.28, noise_amt=0.05, noise_scale=6.0)
make_toon('moss',          (0.07, 0.20, 0.16), (0.22, 0.47, 0.26), (0.55, 0.78, 0.36), rim_color=(0.85, 1.0, 0.55), rim_amt=0.35, noise_amt=0.0)
# glazed teal-blue roof
make_toon('roof_tile',     (0.025, 0.075, 0.23), (0.06, 0.21, 0.44), (0.15, 0.40, 0.64), rim_color=(0.75, 0.95, 1.0), rim_amt=0.55, fres_lo=0.13, fres_hi=0.24, noise_amt=0.07, noise_scale=6.0)
make_toon('tile_ridge',    (0.035, 0.09, 0.25), (0.09, 0.26, 0.50), (0.24, 0.52, 0.74), rim_color=(0.80, 0.97, 1.0), rim_amt=0.55, fres_lo=0.13, fres_hi=0.24, noise_amt=0.06, noise_scale=6.0)
# painted wood
make_toon('wood_cinnabar', (0.20, 0.035, 0.06), (0.55, 0.10, 0.10), (0.90, 0.30, 0.18), rim_color=(1.0, 0.62, 0.36), rim_amt=0.40, noise_amt=0.06, noise_scale=9.0)
make_toon('wood_teal',     (0.02, 0.10, 0.14), (0.06, 0.30, 0.34), (0.18, 0.58, 0.55), rim_color=(0.60, 1.0, 0.9), rim_amt=0.35, noise_amt=0.05, noise_scale=8.0)
make_toon('wood_dark',     (0.06, 0.045, 0.08), (0.18, 0.13, 0.15), (0.36, 0.27, 0.24), rim_color=(0.85, 0.72, 0.58), rim_amt=0.3, noise_amt=0.05, noise_scale=8.0)
make_toon('lacquer',       (0.015, 0.015, 0.035), (0.055, 0.05, 0.085), (0.15, 0.12, 0.14), rim_color=(0.65, 0.75, 1.0), rim_amt=0.3, fres_lo=0.18, fres_hi=0.3)
# metals
make_toon('gilded',        (0.34, 0.19, 0.06), (0.88, 0.56, 0.15), (1.0, 0.86, 0.40), rim_color=(1.0, 1.0, 0.85), rim_amt=0.65, fres_lo=0.12, fres_hi=0.22, noise_amt=0.05, noise_scale=14.0)
make_toon('aged_bronze',   (0.10, 0.13, 0.17), (0.36, 0.31, 0.20), (0.74, 0.58, 0.28), rim_color=(0.95, 0.90, 0.62), rim_amt=0.45, fres_lo=0.14, fres_hi=0.25, noise_amt=0.06, noise_scale=10.0)
make_toon('verdigris',     (0.045, 0.14, 0.17), (0.15, 0.38, 0.36), (0.38, 0.66, 0.56), rim_color=(0.75, 1.0, 0.92), rim_amt=0.4, fres_lo=0.14, fres_hi=0.26, noise_amt=0.07, noise_scale=10.0)
# glow materials
make_flat_emission('name_fire_core', (0.60, 1.0, 0.92), 1.0)
make_flame_shell('name_fire_outer', (0.05, 0.85, 0.78), 0.95, base_alpha=0.30)
make_flat_emission('ember', (1.0, 0.36, 0.06), 1.0)
make_flat_emission('lantern_glow', (1.0, 0.62, 0.18), 1.0)

# ================= outline (inverted hull) =================
outline_mat = bpy.data.materials.new("toon_outline_ink")
outline_mat.use_nodes = True
ont = outline_mat.node_tree; ont.nodes.clear()
oout = ont.nodes.new('ShaderNodeOutputMaterial')
oem = ont.nodes.new('ShaderNodeEmission')
oem.inputs['Color'].default_value = (0.028, 0.020, 0.028, 1.0)
oem.inputs['Strength'].default_value = 1.0
ont.links.new(oem.outputs['Emission'], oout.inputs['Surface'])
outline_mat.use_backface_culling = True
try: outline_mat.use_backface_culling_shadow = True
except Exception: pass

THICK = {
    # big masses
    'roof': 0.0195, 'chamber': 0.0165, 'ashlar_a': 0.018, 'ashlar_b': 0.018,
    'plinth_low': 0.0195, 'plinth_mid': 0.018, 'plinth_high': 0.0165,
    'step_side': 0.0165, 'floor_slab': 0.0135, 'corner_posts': 0.0135,
    'door_jambs': 0.012, 'altar': 0.0105, 'step_low': 0.012, 'step_mid': 0.012, 'step_high': 0.012,
    # tile groups: one thin outline per tile
    'tiles_front': 0.0063, 'tiles_back': 0.0063, 'tiles_left': 0.0063, 'tiles_right': 0.0063,
    'hip_ridges': 0.009, 'main_ridge': 0.009, 'ridge_chiwen': 0.009,
    # structure
    'col_shafts': 0.0083, 'col_bases': 0.009, 'col_capitals': 0.009, 'corner_capitals': 0.009,
    'beam_struts': 0.0075, 'bracket_arms': 0.0075, 'bracket_caps': 0.0075,
    'lower_beam': 0.0075, 'side_beams': 0.0075, 'tie_beam': 0.0075, 'eave_board': 0.0105,
    'dentils': 0.006, 'door_lintel': 0.009, 'door_plinth': 0.009, 'door_threshold': 0.009,
    'back_emblem': 0.0075, 'jamb_studs': 0.0048,
    'plaque_board': 0.009, 'plaque_frame': 0.009, 'plaque_gui': 0.0048, 'plaque_ming': 0.0048,
    # small props
    'bell_chain': 0.0053, 'bell_clapper': 0.0045, 'corner_bell': 0.0048,
    'ridge_jewel': 0.006, 'ridge_jewel_base': 0.0053,
    'ding_bowl': 0.0075, 'ding_ears': 0.006, 'ding_floor': 0.006, 'ding_legs': 0.006, 'ding_rim': 0.006,
    'lantern_l': 0.0075, 'lantern_r': 0.0075,
    'rubble': 0.006, 'moss': 0.006,
}
NO_OUTLINE = {'flame_core', 'flame_outer', 'embers', 'lantern_l_glow', 'lantern_r_glow', 'ground_weathered'}

for ob in list(bpy.data.objects):
    if ob.type != 'MESH':
        continue
    if ob.name in NO_OUTLINE:
        continue
    th = THICK.get(ob.name, 0.005)
    # append outline material slot
    ob.data.materials.append(outline_mat)
    idx = len(ob.material_slots) - 1
    mod = ob.modifiers.new("toon_outline", 'SOLIDIFY')
    mod.thickness = th
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = idx
    try: mod.use_quality_normals = True
    except Exception: pass
    # outline should not affect lighting/shadows in a visible way
    ob.visible_shadow = True

# ================= ground (toon flagstones) =================
bpy.ops.mesh.primitive_plane_add(size=70, location=(0, 0, -0.012))
ground = bpy.context.active_object
ground.name = "ground_weathered"
gmat = bpy.data.materials.new("ground_toon"); gmat.use_nodes = True
nt = gmat.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (700, 0)
diff = nt.nodes.new('ShaderNodeBsdfDiffuse'); diff.location = (-1000, 260); diff.inputs['Color'].default_value = (1, 1, 1, 1)
s2r = nt.nodes.new('ShaderNodeShaderToRGB'); s2r.location = (-820, 260)
nt.links.new(diff.outputs['BSDF'], s2r.inputs['Shader'])
cr = nt.nodes.new('ShaderNodeValToRGB'); cr.location = (-620, 260)
el = cr.color_ramp.elements
el[0].position = 0.0; el[0].color = (0.11, 0.15, 0.33, 1)
el[1].position = 1.0; el[1].color = (0.58, 0.62, 0.74, 1)
def gadd(pos, col):
    e = el.new(pos); e.color = (*col, 1)
gadd(0.20, (0.11, 0.15, 0.33)); gadd(0.26, (0.28, 0.34, 0.54)); gadd(0.56, (0.28, 0.34, 0.54)); gadd(0.62, (0.58, 0.62, 0.74))
nt.links.new(s2r.outputs['Color'], cr.inputs['Fac'])
lit = cr.outputs['Color']
tc = nt.nodes.new('ShaderNodeTexCoord'); tc.location = (-1300, 0)
# tint variation
tint_n = nt.nodes.new('ShaderNodeTexNoise'); tint_n.location = (-1040, 520)
tint_n.inputs['Scale'].default_value = 0.45; tint_n.inputs['Detail'].default_value = 4.0
nt.links.new(tc.outputs['Object'], tint_n.inputs['Vector'])
tint_cr = nt.nodes.new('ShaderNodeValToRGB'); tint_cr.location = (-840, 520)
t0 = tint_cr.color_ramp.elements[0]; t1 = tint_cr.color_ramp.elements[1]
t0.position = 0.28; t0.color = (0.78, 0.82, 0.92, 1)
t1.position = 0.72; t1.color = (1.0, 0.99, 0.95, 1)
nt.links.new(tint_n.outputs['Fac'], tint_cr.inputs['Fac'])
tint_mul = nt.nodes.new('ShaderNodeMixRGB'); tint_mul.blend_type = 'MULTIPLY'; tint_mul.location = (-380, 300)
tint_mul.inputs['Fac'].default_value = 1.0
nt.links.new(lit, tint_mul.inputs['Color1'])
nt.links.new(tint_cr.outputs['Color'], tint_mul.inputs['Color2'])
color_out = tint_mul.outputs['Color']
# warped voronoi flagstone joints
mp0 = nt.nodes.new('ShaderNodeMapping'); mp0.location = (-1300, -180)
mp0.inputs['Scale'].default_value = (0.8, 0.8, 0.8)
nt.links.new(tc.outputs['Object'], mp0.inputs['Vector'])
warp = nt.nodes.new('ShaderNodeTexNoise'); warp.location = (-1300, -420)
warp.inputs['Scale'].default_value = 0.5; warp.inputs['Detail'].default_value = 3.0; warp.inputs['Roughness'].default_value = 0.5
nt.links.new(tc.outputs['Object'], warp.inputs['Vector'])
wsc = nt.nodes.new('ShaderNodeVectorMath'); wsc.operation = 'SCALE'; wsc.location = (-1080, -420)
wsc.inputs['Scale'].default_value = 0.75
nt.links.new(warp.outputs['Color'], wsc.inputs[0])
vadd = nt.nodes.new('ShaderNodeVectorMath'); vadd.operation = 'ADD'; vadd.location = (-900, -180)
nt.links.new(mp0.outputs['Vector'], vadd.inputs[0])
nt.links.new(wsc.outputs['Vector'], vadd.inputs[1])
vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.location = (-700, -180)
vor.feature = 'DISTANCE_TO_EDGE'; vor.inputs['Scale'].default_value = 1.0; vor.inputs['Randomness'].default_value = 1.0
nt.links.new(vadd.outputs['Vector'], vor.inputs['Vector'])
jcr = nt.nodes.new('ShaderNodeValToRGB'); jcr.location = (-480, -180)
je0 = jcr.color_ramp.elements[0]; je1 = jcr.color_ramp.elements[1]
je0.position = 0.009; je0.color = (1, 1, 1, 1)
je1.position = 0.038; je1.color = (0, 0, 0, 1)
nt.links.new(vor.outputs['Distance'], jcr.inputs['Fac'])
jmix = nt.nodes.new('ShaderNodeMixRGB'); jmix.blend_type = 'MIX'; jmix.location = (-100, 260)
jmix.inputs['Color1'].default_value = (*[0.0] * 3, 1.0)
nt.links.new(color_out, jmix.inputs['Color1'])
jmix.inputs['Color2'].default_value = (0.075, 0.10, 0.22, 1.0)
nt.links.new(jcr.outputs['Color'], jmix.inputs['Fac'])
color_out = jmix.outputs['Color']
# moss patches
moss_n = nt.nodes.new('ShaderNodeTexNoise'); moss_n.location = (-700, -520)
moss_n.inputs['Scale'].default_value = 0.75; moss_n.inputs['Detail'].default_value = 5.0; moss_n.inputs['Roughness'].default_value = 0.6
nt.links.new(tc.outputs['Object'], moss_n.inputs['Vector'])
moss_cr = nt.nodes.new('ShaderNodeValToRGB'); moss_cr.location = (-480, -520)
m0 = moss_cr.color_ramp.elements[0]; m1 = moss_cr.color_ramp.elements[1]
m0.position = 0.58; m0.color = (0, 0, 0, 1); m1.position = 0.66; m1.color = (0.85, 0.85, 0.85, 1)
nt.links.new(moss_n.outputs['Fac'], moss_cr.inputs['Fac'])
mmix = nt.nodes.new('ShaderNodeMixRGB'); mmix.blend_type = 'MIX'; mmix.location = (160, 220)
nt.links.new(color_out, mmix.inputs['Color1'])
mmix.inputs['Color2'].default_value = (0.11, 0.28, 0.24, 1.0)
nt.links.new(moss_cr.outputs['Color'], mmix.inputs['Fac'])
em = nt.nodes.new('ShaderNodeEmission'); em.location = (420, 140)
em.inputs['Strength'].default_value = 1.0
nt.links.new(mmix.outputs['Color'], em.inputs['Color'])
nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
ground.data.materials.append(gmat)

# ================= world: painted sky + ambient =================
world = bpy.data.worlds.new("Genshin Sky"); scene.world = world
world.use_nodes = True
wn = world.node_tree; wn.nodes.clear()
wout = wn.nodes.new('ShaderNodeOutputWorld'); wout.location = (700, 0)
wtc = wn.nodes.new('ShaderNodeTexCoord'); wtc.location = (-900, 180)
wsep = wn.nodes.new('ShaderNodeSeparateXYZ'); wsep.location = (-720, 180)
wn.links.new(wtc.outputs['Generated'], wsep.inputs['Vector'])
wmap = wn.nodes.new('ShaderNodeMapRange'); wmap.location = (-540, 180)
wmap.inputs['From Min'].default_value = -0.08; wmap.inputs['From Max'].default_value = 0.55
wn.links.new(wsep.outputs['Z'], wmap.inputs['Value'])
wcr = wn.nodes.new('ShaderNodeValToRGB'); wcr.location = (-320, 180)
we = wcr.color_ramp.elements
we[0].position = 0.0; we[0].color = (1.0, 0.80, 0.56, 1)
we[1].position = 1.0; we[1].color = (0.10, 0.25, 0.55, 1)
def wadd(pos, col):
    e = we.new(pos); e.color = (*col, 1)
wadd(0.16, (0.86, 0.74, 0.62)); wadd(0.42, (0.38, 0.60, 0.84)); wadd(0.72, (0.18, 0.40, 0.72))
wn.links.new(wmap.outputs['Result'], wcr.inputs['Fac'])
bg_sky = wn.nodes.new('ShaderNodeBackground'); bg_sky.location = (-20, 200)
bg_sky.inputs['Strength'].default_value = 1.0
wn.links.new(wcr.outputs['Color'], bg_sky.inputs['Color'])
bg_amb = wn.nodes.new('ShaderNodeBackground'); bg_amb.location = (-20, 20)
bg_amb.inputs['Color'].default_value = (0.50, 0.62, 0.86, 1)
bg_amb.inputs['Strength'].default_value = 0.14
lp = wn.nodes.new('ShaderNodeLightPath'); lp.location = (-320, -160)
wmix = wn.nodes.new('ShaderNodeMixShader'); wmix.location = (300, 80)
wn.links.new(lp.outputs['Is Camera Ray'], wmix.inputs['Fac'])
wn.links.new(bg_amb.outputs['Background'], wmix.inputs[1])
wn.links.new(bg_sky.outputs['Background'], wmix.inputs[2])
wn.links.new(wmix.outputs['Shader'], wout.inputs['Surface'])

# ================= lights =================
sun_data = bpy.data.lights.new("sun_key", 'SUN')
sun_data.energy = 0.95
sun_data.color = (1.0, 0.90, 0.78)
sun_data.angle = math.radians(2.5)
sun = bpy.data.objects.new("sun_key", sun_data)
scene.collection.objects.link(sun)
# beam direction: from front-left-top toward back-right-down
sun.rotation_euler = Vector((0.42, 0.62, -0.72)).to_track_quat('-Z', 'Y').to_euler()
try:
    sun_data.use_shadow = True
    sun_data.shadow_maximum_resolution = 0.005
except Exception: pass

def add_point(name, loc, energy, color, radius):
    ld = bpy.data.lights.new(name, 'POINT'); ld.energy = energy; ld.color = color
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc
    return ob

# point lights removed: Shader-to-RGB turns them into round hotspot discs
# add_point("lantern_L_light", (-0.87, -0.44, 1.19), 9.0, (1.0, 0.55, 0.20), 0.08)
# add_point("lantern_R_light", (0.87, -0.44, 1.19), 9.0, (1.0, 0.55, 0.20), 0.08)
# add_point("name_fire_light", (0.0, 0.04, 1.30), 6.0, (0.10, 0.92, 0.84), 0.10)

# ================= glow halos (Genshin-like bloom sprites) =================
def make_halo_mat(name, color, alpha_center):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (420, 0)
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (-40, 80)
    em.inputs['Color'].default_value = (*color, 1); em.inputs['Strength'].default_value = 1.0
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.location = (-40, -80)
    lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.location = (-520, -100)
    lw.inputs['Blend'].default_value = 0.5
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.location = (-320, -100)
    e0 = cr.color_ramp.elements[0]; e1 = cr.color_ramp.elements[1]
    e0.position = 0.30; e0.color = (alpha_center,) * 3 + (1,)
    e1.position = 0.92; e1.color = (0.0, 0.0, 0.0, 1)
    nt.links.new(lw.outputs['Facing'], cr.inputs['Fac'])
    mixn = nt.nodes.new('ShaderNodeMixShader'); mixn.location = (200, 0)
    nt.links.new(cr.outputs['Color'], mixn.inputs['Fac'])
    nt.links.new(tr.outputs['BSDF'], mixn.inputs[1])
    nt.links.new(em.outputs['Emission'], mixn.inputs[2])
    nt.links.new(mixn.outputs['Shader'], out.inputs['Surface'])
    mat.use_backface_culling = True
    try: mat.surface_render_method = 'BLENDED'
    except Exception: pass
    try: mat.blend_method = 'BLEND'
    except Exception: pass
    return mat

def add_halo(name, center, radius, color, alpha_center):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=radius, location=center)
    ob = bpy.context.active_object; ob.name = name
    for poly in ob.data.polygons: poly.use_smooth = True
    ob.data.materials.append(make_halo_mat(name + "_mat", color, alpha_center))
    try: ob.visible_shadow = False
    except Exception: pass
    return ob

def bbox_center(ob):
    c = Vector((0, 0, 0))
    for corner in ob.bound_box:
        c += ob.matrix_world @ Vector(corner)
    return c / 8.0

for gname in ():
    gob = bpy.data.objects.get(gname)
    if gob:
        add_halo("halo_" + gname, bbox_center(gob), 0.30, (1.0, 0.62, 0.22), 0.42)
flame_ob = None
if flame_ob:
    fc = bbox_center(flame_ob) + Vector((0.0, 0.0, 0.02))
    add_halo("halo_name_fire", fc, 0.36, (0.14, 0.92, 0.84), 0.36)

# ================= distant painted mountains =================
def add_mountain_layer(name, y, peaks, x0, x1, base_z, base_col, top_col):
    pts = [(x0, base_z)] + list(peaks) + [(x1, base_z)]
    verts = [(x, y, z) for x, z in pts]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [list(range(len(verts)))])
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    mat = bpy.data.materials.new(name + "_mat"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (320, 0)
    tc = nt.nodes.new('ShaderNodeTexCoord'); tc.location = (-520, 0)
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); sep.location = (-340, 0)
    nt.links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.location = (-160, 0)
    e0 = cr.color_ramp.elements[0]; e1 = cr.color_ramp.elements[1]
    e0.position = 0.0; e0.color = (*base_col, 1)
    e1.position = 1.0; e1.color = (*top_col, 1)
    nt.links.new(sep.outputs['Z'], cr.inputs['Fac'])
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (40, 0)
    em.inputs['Strength'].default_value = 1.0
    nt.links.new(cr.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    try: mat.use_backface_culling = False
    except Exception: pass
    ob.data.materials.append(mat)

add_mountain_layer("mtn_far", 44.0,
    [(-18, 3.8), (-13, 5.4), (-9, 4.2), (-5, 6.6), (-1, 4.9), (3, 6.0), (6.5, 4.2), (10, 5.7), (14, 4.0), (18, 5.8), (22, 4.2), (26, 5.1), (30, 3.8), (34, 4.6), (38, 3.4)],
    -18, 38, -0.8, (0.58, 0.66, 0.84), (0.74, 0.79, 0.91))
add_mountain_layer("mtn_mid", 33.0,
    [(-14, 2.3), (-10, 3.6), (-6.5, 2.8), (-3, 4.3), (0.5, 3.1), (4, 4.5), (7.5, 2.9), (11, 3.9), (15, 2.7), (19, 3.9), (23, 2.9), (27, 3.5), (31, 2.5), (35, 2.9)],
    -14, 35, -0.8, (0.38, 0.50, 0.76), (0.56, 0.65, 0.85))
add_mountain_layer("mtn_near", 24.0,
    [(-11, 1.3), (-7.5, 2.3), (-4, 1.6), (-0.5, 2.7), (3, 1.8), (7, 3.0), (10.5, 1.9), (14, 2.5), (18, 1.6), (22, 2.4), (26, 1.7), (30, 1.4)],
    -11, 30, -0.8, (0.21, 0.33, 0.60), (0.34, 0.48, 0.75))

# ================= camera =================
cam_data = bpy.data.cameras.new("hero_cam"); cam = bpy.data.objects.new("hero_cam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam.location = (-2.60, -8.05, 1.76)
target = Vector((0.0, -0.20, 1.66))
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam_data.lens = 55
try:
    cam_data.dof.use_dof = False
except Exception: pass

# ================= eevee render settings =================
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples = 64
try: scene.eevee.use_shadows = True
except Exception: pass
try:
    scene.eevee.use_raytracing = False
except Exception: pass
scene.render.resolution_x = 1500
scene.render.resolution_y = 1125
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
try:
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
except Exception as e:
    print('view transform:', e)
scene.view_settings.exposure = 0.0
scene.view_settings.gamma = 1.0

# ================= compositor: bloom =================
try:
    scene.use_nodes = True
    ct = scene.node_tree; ct.nodes.clear()
    rl = ct.nodes.new('CompositorNodeRLayers')
    glare = ct.nodes.new('CompositorNodeGlare')
    glare.glare_type = 'BLOOM'; glare.quality = 'HIGH'
    for key, val in (('Threshold', 0.85), ('Smoothness', 0.35), ('Strength', 0.62), ('Size', 0.72), ('Saturation', 1.15)):
        try:
            if key in glare.inputs: glare.inputs[key].default_value = val
        except Exception: pass
    comp = ct.nodes.new('CompositorNodeComposite')
    ct.links.new(rl.outputs['Image'], glare.inputs['Image'])
    ct.links.new(glare.outputs['Image'], comp.inputs['Image'])
except Exception as e:
    print('compositor skipped:', e)

test_mode = os.environ.get('TOON_TEST', '0') == '1'
if test_mode:
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.eevee.taa_render_samples = 24
    scene.render.filepath = os.path.join(OUT_DIR, "_toon_test.png")
    bpy.ops.render.render(write_still=True)
    print('TOON_TEST_DONE', scene.render.filepath)
    sys.exit(0)

if os.environ.get('TOON_CLOSE', '0') == '1':
    for ob in bpy.data.objects:
        for m in ob.modifiers:
            if m.name == "toon_outline":
                m.thickness *= 0.62
    cam.location = (-1.40, -4.60, 1.86)
    ctg = Vector((0.0, -0.28, 1.78))
    cam.rotation_euler = (ctg - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = 55
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1500
    scene.eevee.taa_render_samples = 48
    scene.render.filepath = CLOSE_PNG
    bpy.ops.render.render(write_still=True)
    _auto_beautify(CLOSE_PNG, 'toon')
    print('TOON_CLOSE_DONE', CLOSE_PNG)
    sys.exit(0)

bpy.ops.wm.save_as_mainfile(filepath=SCENE_BLEND)
scene.render.filepath = HERO_PNG
bpy.ops.render.render(write_still=True)
_auto_beautify(HERO_PNG, 'toon')
print('TOON_HERO_DONE', HERO_PNG)
