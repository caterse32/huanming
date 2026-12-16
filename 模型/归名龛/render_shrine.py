import bpy, math, sys, os
from mathutils import Vector

# 输出目录：默认跟随本脚本所在目录（从任意路径运行均可）
OUT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
HERO_PNG = os.path.join(OUT_DIR, "归名龛-写实渲染.png")
SCENE_BLEND = os.path.join(OUT_DIR, "归名龛-写实场景.blend")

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


# ---------------- material helpers ----------------
def clear_mat(name):
    mat = bpy.data.materials.get(name)
    if not mat:
        return None, None, None, None
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (520, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); bsdf.location = (160, 0)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat, nt, bsdf, out

def set_in(node, name, val):
    if name in node.inputs:
        node.inputs[name].default_value = val

def hexcol(c, a=1.0):
    return (c[0], c[1], c[2], a)

def vary(c, k):
    return tuple(max(0.0, min(1.0, v * k)) for v in c)

def ramp(nt, stops, loc=(0, 0), interp='LINEAR'):
    n = nt.nodes.new('ShaderNodeValToRGB'); n.location = loc
    n.color_ramp.interpolation = interp
    el = n.color_ramp.elements
    el[0].position = stops[0][0]; el[0].color = stops[0][1]
    el[1].position = stops[-1][0]; el[1].color = stops[-1][1]
    for pos, colr in stops[1:-1]:
        e = el.new(pos); e.color = colr
    return n

def noise(nt, vec, scale, detail=8.0, rough=0.6, distortion=0.25, loc=(-700, 0)):
    n = nt.nodes.new('ShaderNodeTexNoise'); n.location = loc
    set_in(n, 'Scale', scale); set_in(n, 'Detail', detail)
    set_in(n, 'Roughness', rough); set_in(n, 'Distortion', distortion)
    nt.links.new(vec, n.inputs['Vector'])
    return n

def mapping(nt, scale=(1, 1, 1), loc=(-900, 0)):
    tc = nt.nodes.new('ShaderNodeTexCoord'); tc.location = (loc[0] - 180, loc[1])
    mp = nt.nodes.new('ShaderNodeMapping'); mp.location = loc
    mp.inputs['Scale'].default_value = scale
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    return mp.outputs['Vector']

def add_ao_grime(nt, color_out, bsdf, strength=0.65, dist=0.28):
    """darken crevices with AO node (Cycles)"""
    try:
        ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.location = (-100, 380)
        ao.samples = 8; set_in(ao, 'Distance', dist); ao.only_local = False
        mr = nt.nodes.new('ShaderNodeMapRange'); mr.location = (60, 380)
        mr.inputs['From Min'].default_value = 0.15; mr.inputs['From Max'].default_value = 0.9
        mr.inputs['To Min'].default_value = 1.0 - strength; mr.inputs['To Max'].default_value = 1.0
        nt.links.new(ao.outputs['AO'], mr.inputs['Value'])
        mixn = nt.nodes.new('ShaderNodeMixRGB'); mixn.blend_type = 'MULTIPLY'; mixn.location = (240, 260)
        mixn.inputs['Fac'].default_value = 1.0
        nt.links.new(color_out, mixn.inputs['Color1'])
        nt.links.new(mr.outputs['Result'], mixn.inputs['Color2'])
        nt.links.new(mixn.outputs['Color'], bsdf.inputs['Base Color'])
    except Exception as e:
        print('AO skip', e)
        nt.links.new(color_out, bsdf.inputs['Base Color'])

def make_weathered(name, stops, rough_lo=0.55, rough_hi=0.92, metallic=0.0,
                   noise_scale=7.0, map_scale=(1, 1, 1),
                   bump_coarse=0.5, bump_fine=0.22, detail=10.0, distortion=0.35,
                   ao_strength=0.65, ao_dist=0.28, rough_vec_scale=1.9):
    mat, nt, bsdf, out = clear_mat(name)
    if not mat:
        return
    vec = mapping(nt, map_scale)
    n1 = noise(nt, vec, noise_scale, detail, 0.62, distortion, (-620, 120))
    n2 = noise(nt, vec, noise_scale * 2.3, 6.0, 0.55, 0.15, (-620, -140))
    n3 = noise(nt, vec, noise_scale * rough_vec_scale, 5.0, 0.5, 0.2, (-620, -380))
    cr = ramp(nt, [(p, hexcol(c)) for p, c in stops], (-360, 220))
    nt.links.new(n1.outputs['Fac'], cr.inputs['Fac'])
    add_ao_grime(nt, cr.outputs['Color'], bsdf, ao_strength, ao_dist)
    rr = ramp(nt, [(0.28, (rough_lo,) * 3 + (1,)), (0.72, (rough_hi,) * 3 + (1,))], (-360, -60))
    nt.links.new(n3.outputs['Fac'], rr.inputs['Fac'])
    nt.links.new(rr.outputs['Color'], bsdf.inputs['Roughness'])
    b1 = nt.nodes.new('ShaderNodeBump'); b1.location = (-120, -220)
    set_in(b1, 'Strength', bump_coarse); set_in(b1, 'Distance', 0.02)
    nt.links.new(n1.outputs['Fac'], b1.inputs['Height'])
    b2 = nt.nodes.new('ShaderNodeBump'); b2.location = (30, -260)
    set_in(b2, 'Strength', bump_fine); set_in(b2, 'Distance', 0.004)
    nt.links.new(n2.outputs['Fac'], b2.inputs['Height'])
    nt.links.new(b1.outputs['Normal'], b2.inputs['Normal'])
    nt.links.new(b2.outputs['Normal'], bsdf.inputs['Normal'])
    set_in(bsdf, 'Metallic', metallic)
    set_in(bsdf, 'IOR', 1.48)

def make_metal(name, base, patina=None, rough_lo=0.25, rough_hi=0.55, metallic=0.9, bump=0.12, patina_amt=0.5):
    mat, nt, bsdf, out = clear_mat(name)
    if not mat:
        return
    vec = mapping(nt, (1, 1, 1))
    n1 = noise(nt, vec, 9.0, 8.0, 0.6, 0.3, (-620, 120))
    n2 = noise(nt, vec, 42.0, 4.0, 0.5, 0.2, (-620, -140))
    if patina:
        cr = ramp(nt, [(0.40 - 0.14 * patina_amt, hexcol(base)), (0.60 - 0.10 * patina_amt, hexcol(patina))], (-360, 220))
    else:
        cr = ramp(nt, [(0.30, hexcol(vary(base, 0.72))), (0.70, hexcol(vary(base, 1.12)))], (-360, 220))
    nt.links.new(n1.outputs['Fac'], cr.inputs['Fac'])
    add_ao_grime(nt, cr.outputs['Color'], bsdf, 0.55, 0.18)
    rr = ramp(nt, [(0.25, (rough_lo,) * 3 + (1,)), (0.75, (rough_hi,) * 3 + (1,))], (-360, -60))
    nt.links.new(n2.outputs['Fac'], rr.inputs['Fac'])
    nt.links.new(rr.outputs['Color'], bsdf.inputs['Roughness'])
    b = nt.nodes.new('ShaderNodeBump'); b.location = (-50, -240)
    set_in(b, 'Strength', bump); set_in(b, 'Distance', 0.006)
    nt.links.new(n2.outputs['Fac'], b.inputs['Height'])
    nt.links.new(b.outputs['Normal'], bsdf.inputs['Normal'])
    set_in(bsdf, 'Metallic', metallic)
    set_in(bsdf, 'IOR', 1.5)

def make_emission_cam(name, color, cam_strength, scene_strength, alpha=1.0, edge_noise=0.0, alpha_var=0.22):
    """bright to camera, gentle to scene so it doesn't wash out the niche"""
    mat, nt, bsdf, out = clear_mat(name)
    if not mat:
        return
    nt.nodes.remove(bsdf)
    lp = nt.nodes.new('ShaderNodeLightPath'); lp.location = (-520, 320)
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.location = (-340, 260)
    mr.inputs['To Min'].default_value = scene_strength
    mr.inputs['To Max'].default_value = cam_strength
    nt.links.new(lp.outputs['Is Camera Ray'], mr.inputs['Value'])
    em = nt.nodes.new('ShaderNodeEmission'); em.location = (-80, 260)
    em.inputs['Color'].default_value = hexcol(color)
    nt.links.new(mr.outputs['Result'], em.inputs['Strength'])
    if alpha >= 0.999:
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    else:
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.location = (-80, 80)
        vmix = nt.nodes.new('ShaderNodeMixShader'); vmix.location = (120, 160)
        if edge_noise > 0:
            vec = mapping(nt, (1, 1, 1), (-900, -200))
            n = noise(nt, vec, edge_noise, 5.0, 0.62, 0.5, (-640, -200))
            cr = ramp(nt, [(0.28, (max(0.02, alpha - alpha_var),) * 3 + (1,)),
                           (0.72, (min(1.0, alpha + alpha_var),) * 3 + (1,))], (-420, -200))
            nt.links.new(n.outputs['Fac'], cr.inputs['Fac'])
            nt.links.new(cr.outputs['Color'], vmix.inputs['Fac'])
        else:
            vmix.inputs['Fac'].default_value = alpha
        nt.links.new(tr.outputs['BSDF'], vmix.inputs[1])
        nt.links.new(em.outputs['Emission'], vmix.inputs[2])
        nt.links.new(vmix.outputs['Shader'], out.inputs['Surface'])
        try: mat.surface_render_method = 'BLENDED'
        except Exception: pass
        try: mat.blend_method = 'BLEND'
        except Exception: pass

# ---------------- stone ----------------
make_weathered('stone_dark',  [(0.28, hexcol((0.035, 0.040, 0.040))), (0.52, hexcol((0.075, 0.080, 0.080))), (0.74, hexcol((0.14, 0.145, 0.14)))], 0.55, 0.92, noise_scale=5.5, bump_coarse=0.7, bump_fine=0.3, ao_strength=0.7)
make_weathered('stone_base',  [(0.28, hexcol((0.06, 0.062, 0.058))), (0.52, hexcol((0.12, 0.12, 0.112))), (0.74, hexcol((0.21, 0.20, 0.18)))], 0.52, 0.9, noise_scale=6.0, bump_coarse=0.65, bump_fine=0.3, ao_strength=0.65)
make_weathered('stone_trim',  [(0.28, hexcol((0.11, 0.10, 0.085))), (0.52, hexcol((0.22, 0.205, 0.175))), (0.74, hexcol((0.34, 0.31, 0.26)))], 0.48, 0.88, noise_scale=7.0, bump_coarse=0.55, bump_fine=0.25, ao_strength=0.6)
make_weathered('stone_wall',  [(0.28, hexcol((0.07, 0.068, 0.06))), (0.52, hexcol((0.15, 0.14, 0.122))), (0.74, hexcol((0.25, 0.23, 0.20)))], 0.52, 0.9, noise_scale=6.5, bump_coarse=0.6, bump_fine=0.3, ao_strength=0.72, ao_dist=0.4)
make_weathered('stone_block_a', [(0.28, hexcol((0.085, 0.082, 0.072))), (0.52, hexcol((0.175, 0.165, 0.145))), (0.74, hexcol((0.29, 0.27, 0.235)))], 0.5, 0.9, noise_scale=8.0, bump_coarse=0.6, bump_fine=0.3, ao_strength=0.7)
make_weathered('stone_block_b', [(0.28, hexcol((0.055, 0.056, 0.05))), (0.52, hexcol((0.12, 0.118, 0.105))), (0.74, hexcol((0.20, 0.19, 0.17)))], 0.55, 0.92, noise_scale=8.0, bump_coarse=0.65, bump_fine=0.3, ao_strength=0.7)
make_weathered('moss', [(0.28, hexcol((0.02, 0.035, 0.012))), (0.52, hexcol((0.05, 0.09, 0.032))), (0.75, hexcol((0.11, 0.15, 0.05)))], 0.82, 1.0, noise_scale=22.0, bump_coarse=0.85, bump_fine=0.45, detail=8.0, ao_strength=0.4, ao_dist=0.1)

# ---------------- roof tile: dark wet slate ----------------
make_weathered('roof_tile',
               [(0.26, hexcol((0.012, 0.016, 0.022))), (0.48, hexcol((0.032, 0.042, 0.055))), (0.66, hexcol((0.075, 0.085, 0.095))), (0.84, hexcol((0.13, 0.125, 0.11)))],
               0.16, 0.62, noise_scale=8.0, map_scale=(1.4, 1.4, 0.7), bump_coarse=0.45, bump_fine=0.25, detail=9.0, distortion=0.2, ao_strength=0.68, ao_dist=0.22, rough_vec_scale=1.6)
make_weathered('tile_ridge',
               [(0.26, hexcol((0.022, 0.028, 0.036))), (0.5, hexcol((0.06, 0.07, 0.082))), (0.74, hexcol((0.12, 0.12, 0.115)))],
               0.2, 0.62, noise_scale=9.0, map_scale=(1.3, 1.3, 1.0), bump_coarse=0.45, bump_fine=0.22, detail=8.0, ao_strength=0.55, ao_dist=0.18)

# ---------------- wood ----------------
make_weathered('wood_cinnabar',
               [(0.26, hexcol((0.035, 0.010, 0.008))), (0.5, hexcol((0.115, 0.026, 0.018))), (0.7, hexcol((0.21, 0.055, 0.032))), (0.86, hexcol((0.30, 0.11, 0.06)))],
               0.3, 0.68, noise_scale=11.0, map_scale=(2.2, 2.2, 0.25), bump_coarse=0.38, bump_fine=0.25, detail=8.0, distortion=0.12, ao_strength=0.72, ao_dist=0.3)
make_weathered('wood_teal',
               [(0.26, hexcol((0.008, 0.035, 0.032))), (0.5, hexcol((0.02, 0.095, 0.083))), (0.72, hexcol((0.055, 0.17, 0.148))), (0.86, hexcol((0.11, 0.2, 0.16)))],
               0.32, 0.72, noise_scale=12.0, map_scale=(2.0, 2.0, 0.45), bump_coarse=0.32, bump_fine=0.22, detail=7.0, ao_strength=0.7, ao_dist=0.25)
make_weathered('wood_dark',
               [(0.26, hexcol((0.014, 0.010, 0.007))), (0.52, hexcol((0.04, 0.028, 0.02))), (0.76, hexcol((0.085, 0.06, 0.042)))],
               0.34, 0.74, noise_scale=10.0, map_scale=(2.0, 2.0, 0.3), bump_coarse=0.4, bump_fine=0.24, detail=7.0, ao_strength=0.7, ao_dist=0.25)
make_weathered('lacquer',
               [(0.28, hexcol((0.006, 0.005, 0.004))), (0.55, hexcol((0.018, 0.014, 0.012))), (0.8, hexcol((0.045, 0.032, 0.024)))],
               0.12, 0.4, noise_scale=14.0, bump_coarse=0.15, bump_fine=0.1, detail=6.0, ao_strength=0.3)

# ---------------- metals ----------------
make_metal('gilded', (0.95, 0.68, 0.24), patina=(0.30, 0.17, 0.05), rough_lo=0.16, rough_hi=0.42, metallic=0.96, bump=0.12, patina_amt=0.25)
make_metal('aged_bronze', (0.55, 0.37, 0.14), patina=(0.10, 0.28, 0.21), rough_lo=0.22, rough_hi=0.55, metallic=0.9, bump=0.2, patina_amt=0.5)
make_metal('verdigris', (0.20, 0.13, 0.055), patina=(0.04, 0.27, 0.20), rough_lo=0.35, rough_hi=0.75, metallic=0.7, bump=0.3, patina_amt=0.8)

# ---------------- fire & glow ----------------
make_emission_cam('name_fire_outer', (0.04, 0.85, 0.72), 4.2, 0.35, alpha=0.27, edge_noise=22.0, alpha_var=0.14)
make_emission_cam('name_fire_core', (0.5, 1.0, 0.9), 15.0, 2.0, alpha=1.0)
make_emission_cam('ember', (1.0, 0.22, 0.02), 7.0, 1.2, alpha=1.0)
make_emission_cam('lantern_glow', (1.0, 0.44, 0.12), 24.0, 3.0, alpha=1.0)

# ---------------- ground ----------------
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.012))
ground = bpy.context.active_object
ground.name = "ground_weathered"
gmat = bpy.data.materials.new("ground_procedural"); gmat.use_nodes = True
nt = gmat.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (520, 0)
bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); bsdf.location = (160, 0)
nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
tc = nt.nodes.new('ShaderNodeTexCoord'); tc.location = (-1250, 0)
# warp coordinates to break up voronoi cells
mp0 = nt.nodes.new('ShaderNodeMapping'); mp0.location = (-1070, -60)
mp0.inputs['Scale'].default_value = (0.85, 0.85, 0.85)
nt.links.new(tc.outputs['Object'], mp0.inputs['Vector'])
warp = nt.nodes.new('ShaderNodeTexNoise'); warp.location = (-1070, -300)
set_in(warp, 'Scale', 0.55); set_in(warp, 'Detail', 4.0); set_in(warp, 'Roughness', 0.55); set_in(warp, 'Distortion', 0.4)
nt.links.new(tc.outputs['Object'], warp.inputs['Vector'])
wscale = nt.nodes.new('ShaderNodeVectorMath'); wscale.operation = 'SCALE'; wscale.location = (-850, -300)
wscale.inputs['Scale'].default_value = 0.85
nt.links.new(warp.outputs['Color'], wscale.inputs[0])
vadd = nt.nodes.new('ShaderNodeVectorMath'); vadd.operation = 'ADD'; vadd.location = (-670, -120)
nt.links.new(mp0.outputs['Vector'], vadd.inputs[0])
nt.links.new(wscale.outputs['Vector'], vadd.inputs[1])
# irregular flagstones
vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.location = (-480, -120)
vor.feature = 'DISTANCE_TO_EDGE'; set_in(vor, 'Scale', 1.0); set_in(vor, 'Randomness', 1.0)
nt.links.new(vadd.outputs['Vector'], vor.inputs['Vector'])
cr_joint = ramp(nt, [(0.0, (0.0, 0.0, 0.0, 1)), (0.035, (1, 1, 1, 1))], (-280, -120), 'EASE')
nt.links.new(vor.outputs['Distance'], cr_joint.inputs['Fac'])
# colour: mossy joints + stone variation
n_big = nt.nodes.new('ShaderNodeTexNoise'); n_big.location = (-700, 240)
set_in(n_big, 'Scale', 0.42); set_in(n_big, 'Detail', 10.0); set_in(n_big, 'Roughness', 0.68); set_in(n_big, 'Distortion', 0.6)
nt.links.new(tc.outputs['Object'], n_big.inputs['Vector'])
cr_stone = ramp(nt, [(0.28, hexcol((0.016, 0.019, 0.017))), (0.5, hexcol((0.042, 0.045, 0.040))), (0.68, hexcol((0.080, 0.077, 0.066))), (0.84, hexcol((0.03, 0.043, 0.028)))], (-440, 240))
nt.links.new(n_big.outputs['Fac'], cr_stone.inputs['Fac'])
cr_jointcol = ramp(nt, [(0.0, (0.012, 0.018, 0.011, 1)), (0.6, (0.035, 0.05, 0.028, 1)), (1.0, (0.07, 0.085, 0.06, 1))], (-440, 20))
nt.links.new(n_big.outputs['Fac'], cr_jointcol.inputs['Fac'])
mix = nt.nodes.new('ShaderNodeMixRGB'); mix.blend_type = 'MIX'; mix.location = (-160, 200)
nt.links.new(cr_joint.outputs['Color'], mix.inputs['Fac'])
nt.links.new(cr_jointcol.outputs['Color'], mix.inputs['Color1'])
nt.links.new(cr_stone.outputs['Color'], mix.inputs['Color2'])
add_ao_grime(nt, mix.outputs['Color'], bsdf, 0.55, 0.5)
# roughness wet patches
cr_r = ramp(nt, [(0.32, (0.10, 0.10, 0.10, 1)), (0.52, (0.34, 0.34, 0.34, 1)), (0.78, (0.82, 0.82, 0.82, 1))], (-440, -360))
nt.links.new(n_big.outputs['Fac'], cr_r.inputs['Fac'])
nt.links.new(cr_r.outputs['Color'], bsdf.inputs['Roughness'])
b1 = nt.nodes.new('ShaderNodeBump'); b1.location = (-180, -220)
set_in(b1, 'Strength', 0.4); set_in(b1, 'Distance', 0.025)
inv = nt.nodes.new('ShaderNodeInvert'); inv.location = (-300, -220)
nt.links.new(cr_joint.outputs['Color'], inv.inputs['Color'])
nt.links.new(inv.outputs['Color'], b1.inputs['Height'])
b2 = nt.nodes.new('ShaderNodeBump'); b2.location = (0, -280)
set_in(b2, 'Strength', 0.5); set_in(b2, 'Distance', 0.008)
n_fine = noise(nt, tc.outputs['Object'], 16.0, 8.0, 0.6, 0.4, (-280, -520))
nt.links.new(n_fine.outputs['Fac'], b2.inputs['Height'])
nt.links.new(b1.outputs['Normal'], b2.inputs['Normal'])
nt.links.new(b2.outputs['Normal'], bsdf.inputs['Normal'])
set_in(bsdf, 'Metallic', 0.0); set_in(bsdf, 'IOR', 1.45)
ground.data.materials.append(gmat)

# ---------------- world ----------------
world = bpy.data.worlds.new("Dusk World"); scene.world = world
world.use_nodes = True
wn = world.node_tree; wn.nodes.clear()
wout = wn.nodes.new('ShaderNodeOutputWorld')
bg = wn.nodes.new('ShaderNodeBackground'); bg.location = (-100, 0)
wtc = wn.nodes.new('ShaderNodeTexCoord'); wtc.location = (-1000, 0)
wsep = wn.nodes.new('ShaderNodeSeparateXYZ'); wsep.location = (-820, 0)
wn.links.new(wtc.outputs['Generated'], wsep.inputs['Vector'])
wmap = wn.nodes.new('ShaderNodeMapRange'); wmap.location = (-640, 0)
wmap.inputs['From Min'].default_value = -0.2; wmap.inputs['From Max'].default_value = 0.7
wn.links.new(wsep.outputs['Z'], wmap.inputs['Value'])
wramp = ramp(wn, [(0.0, (0.006, 0.008, 0.012, 1)), (0.32, (0.045, 0.056, 0.075, 1)), (0.52, (0.030, 0.042, 0.066, 1)), (1.0, (0.004, 0.007, 0.015, 1))], (-400, 0))
wn.links.new(wmap.outputs['Result'], wramp.inputs['Fac'])
wn.links.new(wramp.outputs['Color'], bg.inputs['Color'])
set_in(bg, 'Strength', 0.28)
wn.links.new(bg.outputs['Background'], wout.inputs['Surface'])

# ---------------- lights ----------------
def add_area(name, loc, target, energy, color, size):
    ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.color = color; ld.size = size; ld.shape = 'DISK'
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob

def add_point(name, loc, energy, color, radius):
    ld = bpy.data.lights.new(name, 'POINT'); ld.energy = energy; ld.color = color; ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc
    return ob

# cool moon/dusk key from front-left, softer
add_area("key_dusk_cool", (-5.2, -6.0, 7.0), (0, -0.2, 1.6), 620, (0.50, 0.63, 0.92), 5.5)
# low warm rim from right-back to catch roof edges & right column
add_area("rim_warm_dusk", (5.4, 1.8, 3.6), (0, 0, 1.8), 520, (1.0, 0.55, 0.30), 6.0)
# cold back rim for silhouette
add_area("rim_back_cool", (2.6, 6.2, 6.8), (0, 0.2, 2.4), 1100, (0.42, 0.60, 0.95), 5.0)
# faint warm front fill so stone steps read
add_area("fill_front_dim", (3.8, -6.4, 2.0), (0, 0, 1.2), 110, (1.0, 0.72, 0.5), 5.0)
# practical lights
add_point("lantern_L_light", (-0.87, -0.44, 1.19), 9.0, (1.0, 0.38, 0.08), 0.05)
add_point("lantern_R_light", (0.87, -0.44, 1.19), 9.0, (1.0, 0.38, 0.08), 0.05)
add_point("name_fire_light", (0.0, 0.05, 1.33), 4.0, (0.08, 0.95, 0.80), 0.07)

# ---------------- mist volume (subtle) ----------------
mists_on = os.environ.get('SHRINE_MIST', '1') == '1'
if mists_on:
    try:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 3.2))
        fog = bpy.context.active_object; fog.name = "ground_mist_volume"
        fog.scale = (38, 38, 6.6)
        fmat = bpy.data.materials.new("mist_volume"); fmat.use_nodes = True
        fnt = fmat.node_tree; fnt.nodes.clear()
        fout = fnt.nodes.new('ShaderNodeOutputMaterial')
        vs = fnt.nodes.new('ShaderNodeVolumeScatter')
        vs.inputs['Color'].default_value = (0.52, 0.64, 0.80, 1.0)
        vs.inputs['Density'].default_value = 0.0095
        vs.inputs['Anisotropy'].default_value = 0.45
        fnt.links.new(vs.outputs['Volume'], fout.inputs['Volume'])
        fog.data.materials.append(fmat)
        fog.visible_shadow = False
    except Exception as e:
        print('mist skip', e)

# ---------------- camera ----------------
cam_data = bpy.data.cameras.new("hero_cam"); cam = bpy.data.objects.new("hero_cam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam.location = (-2.65, -8.05, 1.78)
target = Vector((0.0, -0.20, 1.68))
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam_data.lens = 55
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = (target - cam.location).length
cam_data.dof.aperture_fstop = 6.3

# ---------------- render settings ----------------
scene.render.engine = 'CYCLES'
scene.cycles.samples = 84
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.025
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.cycles.diffuse_bounces = 3
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 4
scene.cycles.transparent_max_bounces = 12
scene.cycles.volume_bounces = 1
scene.cycles.volume_step_rate = 2.0
scene.render.resolution_x = 1500
scene.render.resolution_y = 1125
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception as e:
    print('view transform:', e)
scene.view_settings.exposure = 0.18

try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'METAL')
    if any(d.use for d in prefs.devices):
        scene.cycles.device = 'GPU'
        print('CYCLES_DEVICE GPU Metal')
    else:
        scene.cycles.device = 'CPU'
except Exception as e:
    print('GPU setup failed:', e)
    scene.cycles.device = 'CPU'

# ---------------- compositor: glare + subtle grade ----------------
try:
    scene.use_nodes = True
    ct = scene.node_tree
    ct.nodes.clear()
    rl = ct.nodes.new('CompositorNodeRLayers')
    glare = ct.nodes.new('CompositorNodeGlare')
    glare.glare_type = 'FOG_GLOW'
    glare.quality = 'MEDIUM'
    try: glare.threshold = 0.9
    except Exception: pass
    try: glare.size = 7
    except Exception: pass
    comp = ct.nodes.new('CompositorNodeComposite')
    ct.links.new(rl.outputs['Image'], glare.inputs['Image'])
    ct.links.new(glare.outputs['Image'], comp.inputs['Image'])
except Exception as e:
    print('compositor skipped:', e)

test_mode = os.environ.get('SHRINE_TEST', '0') == '1'
if test_mode:
    scene.render.resolution_x = 900
    scene.render.resolution_y = 675
    scene.cycles.samples = 24
    scene.cycles.adaptive_threshold = 0.05
    scene.render.filepath = os.path.join(OUT_DIR, "_test_render.png")
    bpy.ops.render.render(write_still=True)
    print('TEST_RENDER_DONE', scene.render.filepath)
    sys.exit(0)

if os.environ.get('SHRINE_CLOSE', '0') == '1':
    close_png = os.path.join(OUT_DIR, "归名龛-写实特写.png")
    cam.location = (-1.35, -4.35, 1.86)
    ctg = Vector((0.0, -0.28, 1.78))
    cam.rotation_euler = (ctg - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = 58
    cam_data.dof.focus_distance = (ctg - cam.location).length
    cam_data.dof.aperture_fstop = 5.0
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1500
    scene.cycles.samples = 72
    scene.cycles.adaptive_threshold = 0.03
    scene.render.filepath = close_png
    bpy.ops.render.render(write_still=True)
    _auto_beautify(close_png, 'real')
    print('CLOSE_DONE', close_png)
    sys.exit(0)

bpy.ops.wm.save_as_mainfile(filepath=SCENE_BLEND)
scene.render.filepath = HERO_PNG
bpy.ops.render.render(write_still=True)
_auto_beautify(HERO_PNG, 'real')
print('HERO_DONE', HERO_PNG)
