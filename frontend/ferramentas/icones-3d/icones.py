# Ícones 3D dos passos do "Como funciona" (#144), no estilo dos alimentos e das moedas da cena.
# Roda no Blender sem janela:
#   ~/Applications/Blender.app/Contents/MacOS/Blender -b --python frontend/ferramentas/icones-3d/icones.py -- <pasta-de-saida>
# Gera um PNG transparente por ícone; depois, converta para .webp em frontend/public/img/passos/.
import math
import sys

import bpy
from mathutils import Vector

SAIDA = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/icones"
TAMANHO = 384


def limpar():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cena = bpy.context.scene
    cena.render.engine = "CYCLES"
    cena.cycles.samples = 96
    cena.cycles.use_denoising = True
    cena.render.film_transparent = True
    cena.render.resolution_x = cena.render.resolution_y = TAMANHO
    cena.render.image_settings.file_format = "PNG"
    cena.render.image_settings.color_mode = "RGBA"
    cena.view_settings.view_transform = "AgX"
    cena.view_settings.look = "AgX - Punchy"
    mundo = bpy.data.worlds.new("mundo")
    cena.world = mundo
    mundo.use_nodes = True
    fundo = next(n for n in mundo.node_tree.nodes if n.type == "BACKGROUND")
    fundo.inputs[0].default_value = (0.9, 0.88, 0.85, 1)
    fundo.inputs[1].default_value = 0.6


def material(nome, cor, rugosidade=0.35, metal=0.0, transmissao=0.0, brilho=0.0):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*cor, 1)
    b.inputs["Roughness"].default_value = rugosidade
    b.inputs["Metallic"].default_value = metal
    b.inputs["Transmission Weight"].default_value = transmissao
    b.inputs["Coat Weight"].default_value = brilho
    return m


def hex_(h):
    h = h.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def arredondar(obj, largura=0.08, segmentos=6):
    mod = obj.modifiers.new("bisel", "BEVEL")
    mod.width = largura
    mod.segments = segmentos
    mod.limit_method = "NONE"
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth()
    return obj


def cubo(tam, pos=(0, 0, 0), mat=None, bisel=0.08, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=pos, rotation=rot)
    o = bpy.context.object
    o.scale = (tam[0] / 2, tam[1] / 2, tam[2] / 2)
    bpy.ops.object.transform_apply(scale=True)
    if bisel:
        arredondar(o, bisel)
    if mat:
        o.data.materials.append(mat)
    return o


def cilindro(
    raio, altura, pos=(0, 0, 0), rot=(0, 0, 0), mat=None, lados=48, bisel=0.03
):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=lados, radius=raio, depth=altura, location=pos, rotation=rot
    )
    o = bpy.context.object
    if bisel:
        arredondar(o, bisel, 4)
    else:
        bpy.ops.object.shade_smooth()
    if mat:
        o.data.materials.append(mat)
    return o


def esfera(raio, pos, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=raio, location=pos, segments=32, ring_count=16
    )
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    return o


def texto(corpo, tam, pos, mat, profundidade=0.12):
    bpy.ops.object.text_add(location=pos, rotation=(math.pi / 2, 0, 0))
    o = bpy.context.object
    o.data.body = corpo
    o.data.size = tam
    o.data.extrude = profundidade
    o.data.bevel_depth = 0.025
    o.data.align_x = "CENTER"
    o.data.align_y = "CENTER"
    o.data.materials.append(mat)
    return o


def grupo(objs, rot=(0, 0, 0)):
    bpy.ops.object.empty_add(location=(0, 0, 0))
    raiz = bpy.context.object
    for o in objs:
        o.parent = raiz
    raiz.rotation_euler = rot
    return raiz


def luzes_e_camera():
    def area(nome, pos, energia, tam):
        bpy.ops.object.light_add(type="AREA", location=pos)
        luz = bpy.context.object
        luz.data.energy = energia
        luz.data.size = tam
        direcao = Vector((0, 0, 0)) - luz.location
        luz.rotation_euler = direcao.to_track_quat("-Z", "Y").to_euler()
        return luz

    area("chave", (-3, -4, 5), 900, 4)
    area("preenche", (4, -3, 1.5), 300, 5)
    area("contorno", (1, 4, 4), 500, 3)

    # Câmera ortográfica de frente, um pouco de cima, enquadrando tudo com margem.
    bpy.context.view_layer.update()
    pontos = []
    for o in bpy.context.scene.objects:
        if o.type in {"MESH", "FONT"}:
            pontos += [o.matrix_world @ Vector(c) for c in o.bound_box]
    centro = sum(pontos, Vector()) / len(pontos)
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    direcao = Vector((0, -1, 0.3)).normalized()
    cam.location = centro + direcao * 20
    cam.rotation_euler = (-direcao).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    bpy.context.scene.camera = cam
    bpy.context.view_layer.update()
    inversa = cam.matrix_world.inverted()
    local = [inversa @ p for p in pontos]
    xs, ys = [p.x for p in local], [p.y for p in local]
    cam.data.ortho_scale = max(max(xs) - min(xs), max(ys) - min(ys)) * 1.12
    escala = cam.data.ortho_scale
    cam.data.shift_x = (max(xs) + min(xs)) / 2 / escala
    cam.data.shift_y = (max(ys) + min(ys)) / 2 / escala


# ---------- Cores do projeto ----------
AMARELO = hex_("#e3b62f")
CREME = hex_("#fbf3df")
MARROM = hex_("#463708")
VERDE = hex_("#3e9d4b")


def balao(rotulo=None):
    """Balão de conversa: creme com três pontinhos, ou amarelo com uma letra."""
    cor = AMARELO if rotulo else CREME
    m = material("balao", cor, 0.3, brilho=0.4)
    corpo = cubo((2.2, 0.7, 1.6), mat=m, bisel=0.34)
    bpy.ops.mesh.primitive_cone_add(
        vertices=32,
        radius1=0.32,
        depth=0.7,
        location=(-0.55, 0, -0.95),
        rotation=(0, math.radians(200), 0),
    )
    rabo = bpy.context.object
    rabo.scale.y = 0.75
    bpy.ops.object.shade_smooth()
    rabo.data.materials.append(m)
    objs = [corpo, rabo]
    if rotulo:
        objs.append(
            texto(rotulo, 1.35, (0, -0.36, 0.02), material("letra", MARROM, 0.4))
        )
    else:
        ponto = material("ponto", AMARELO, 0.3, brilho=0.4)
        objs += [esfera(0.2, (x, -0.33, 0.02), ponto) for x in (-0.55, 0, 0.55)]
    grupo(objs, (0, 0, math.radians(-12)))


def selo():
    """Selo verde com o sinal de conferido."""
    verde = material("verde", VERDE, 0.3, brilho=0.5)
    disco = cilindro(
        1.1, 0.35, rot=(math.pi / 2, 0, 0), mat=verde, lados=24, bisel=0.12
    )
    borda = cilindro(
        0.9,
        0.38,
        rot=(math.pi / 2, 0, 0),
        mat=material("verde-claro", hex_("#5cc26a"), 0.3),
        bisel=0.08,
    )
    branco = material("branco", CREME, 0.3)
    curto = cubo(
        (0.6, 0.3, 0.24),
        pos=(-0.33, -0.28, -0.08),
        rot=(0, math.radians(45), 0),
        mat=branco,
        bisel=0.1,
    )
    longo = cubo(
        (1.15, 0.3, 0.24),
        pos=(0.14, -0.28, 0.0),
        rot=(0, math.radians(-50), 0),
        mat=branco,
        bisel=0.1,
    )
    grupo([disco, borda, curto, longo], (0, 0, math.radians(10)))


def livro():
    """Livro de receitas: capa vermelha, folhas creme e uma fita amarela."""
    capa = material("capa", hex_("#c8452f"), 0.4, brilho=0.3)
    folhas = material("folhas", CREME, 0.6)
    a = cubo((1.6, 0.42, 2.0), mat=capa, bisel=0.08)
    b = cubo((1.45, 0.34, 1.9), pos=(0.1, 0, 0), mat=folhas, bisel=0.04)
    fita = cubo(
        (0.22, 0.05, 0.7),
        pos=(0.35, 0.18, -1.15),
        mat=material("fita", AMARELO, 0.35),
        bisel=0.02,
    )
    garfo = texto(
        "♥", 0.8, (-0.05, -0.23, 0.1), material("enfeite", AMARELO, 0.3), 0.05
    )
    grupo([a, b, fita, garfo], (math.radians(-8), 0, math.radians(-18)))


def camera_foto():
    """Câmera fotográfica escura com a lente e uma faixa amarela."""
    corpo = material("corpo", hex_("#3b3631"), 0.45, brilho=0.3)
    a = cubo((2.3, 0.9, 1.5), mat=corpo, bisel=0.22)
    topo = cubo((0.7, 0.6, 0.35), pos=(-0.55, 0.05, 0.85), mat=corpo, bisel=0.1)
    faixa = cubo(
        (2.32, 0.92, 0.3),
        pos=(0, 0, 0.35),
        mat=material("faixa", AMARELO, 0.35, brilho=0.4),
        bisel=0.12,
    )
    anel = cilindro(
        0.6,
        0.5,
        pos=(0, -0.55, -0.05),
        rot=(math.pi / 2, 0, 0),
        mat=material("anel", hex_("#cfcfcf"), 0.25, metal=1),
        bisel=0.08,
    )
    lente = cilindro(
        0.42,
        0.52,
        pos=(0, -0.58, -0.05),
        rot=(math.pi / 2, 0, 0),
        mat=material("lente", hex_("#2c4b78"), 0.05, brilho=1),
        bisel=0.06,
    )
    flash = cubo(
        (0.35, 0.1, 0.22),
        pos=(0.75, -0.47, 0.35),
        mat=material("flash", CREME, 0.2),
        bisel=0.04,
    )
    grupo([a, topo, faixa, anel, lente, flash], (0, 0, math.radians(-16)))


def lapis():
    """Lápis amarelo deitado na diagonal."""
    madeira = material("madeira", hex_("#f0c896"), 0.6)
    corpo = cilindro(
        0.28, 2.4, mat=material("lapis", AMARELO, 0.35, brilho=0.4), lados=6, bisel=0.03
    )
    bpy.ops.mesh.primitive_cone_add(
        vertices=6,
        radius1=0.28,
        depth=0.6,
        location=(0, 0, -1.5),
        rotation=(math.pi, 0, 0),
    )
    ponta = bpy.context.object
    ponta.data.materials.append(madeira)
    bpy.ops.mesh.primitive_cone_add(
        vertices=24,
        radius1=0.09,
        depth=0.2,
        location=(0, 0, -1.72),
        rotation=(math.pi, 0, 0),
    )
    grafite = bpy.context.object
    bpy.ops.object.shade_smooth()
    grafite.data.materials.append(material("grafite", hex_("#3a3a3a"), 0.3))
    anel = cilindro(
        0.3,
        0.3,
        pos=(0, 0, 1.35),
        mat=material("metal", hex_("#c9c9c9"), 0.25, metal=1),
        bisel=0.04,
    )
    borracha = cilindro(
        0.29,
        0.4,
        pos=(0, 0, 1.68),
        mat=material("borracha", hex_("#ef8a96"), 0.5),
        bisel=0.1,
    )
    grupo([corpo, ponta, grafite, anel, borracha], (0, math.radians(-48), 0))


def lupa():
    """Lupa dourada, como as moedas, com o vidro azulado."""
    dourado = material("dourado", hex_("#e3b62f"), 0.22, metal=1)
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.85,
        minor_radius=0.14,
        location=(0, 0, 0),
        rotation=(math.pi / 2, 0, 0),
        major_segments=64,
        minor_segments=24,
    )
    aro = bpy.context.object
    bpy.ops.object.shade_smooth()
    aro.data.materials.append(dourado)
    vidro = cilindro(
        0.8,
        0.06,
        rot=(math.pi / 2, 0, 0),
        mat=material("vidro", hex_("#d6f1ff"), 0.02, transmissao=0.5, brilho=1),
        bisel=0.02,
    )
    cabo = cilindro(
        0.17,
        1.3,
        pos=(1.12, 0, -1.12),
        rot=(0, math.radians(-45), 0),
        mat=material("cabo", hex_("#7a3b1f"), 0.4, brilho=0.4),
        bisel=0.08,
    )
    grupo([aro, vidro, cabo], (0, 0, math.radians(-8)))


ICONES = {
    "conversa": balao,
    "pergunta": lambda: balao("?"),
    "conferido": selo,
    "livro": livro,
    "camera": camera_foto,
    "lapis": lapis,
    "lupa": lupa,
}

so = sys.argv[sys.argv.index("--") + 2 :] if "--" in sys.argv else []
for nome, fazer in ICONES.items():
    if so and nome not in so:
        continue
    limpar()
    fazer()
    luzes_e_camera()
    bpy.context.scene.render.filepath = f"{SAIDA}/{nome}.png"
    bpy.ops.render.render(write_still=True)
    print("gerado", nome)
