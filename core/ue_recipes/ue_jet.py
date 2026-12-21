"""Unreal: F-11F по записи jet_record.py → Level Sequence → Movie Render Queue (05.12, чат mcp-apps).
Запуск: через Content/Python/init_unreal.py проекта (env ALTRON_UE_SCRIPT=этот файл, ALTRON_ARGS=JSON):
  {"glb": jet_B.glb, "anim": jet_B_anim.json, "out_dir": кадры, "pkg": "J…", "w": 720, "h": 1280, "warmup": 32}
Небо — физическое (SkyAtmosphere + VolumetricCloud + солнце), море — большая глянцевая плоскость, Lumen.
Пулы (снаряды, искры, дым…) — StaticMeshActor-слоты из образцов POOL_<меш>, вне кадра — масштаб 0.
"""
import json
import os
import traceback

import unreal

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
PKG = "/Game/" + (A.get("pkg") or "Jet")
MAP = PKG + "/Map"
FPS = 30
EAS = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
State = {"step": "start", "t": 0}


def say(m):
    unreal.log_warning("UETANK " + str(m))


def done(ok, msg=""):
    say(("OK " if ok else "FAIL ") + msg)
    try:
        unreal.unregister_slate_post_tick_callback(State["h"])
    except Exception:  # noqa: BLE001
        pass
    unreal.SystemLibrary.quit_editor()


def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0)):
    return EAS.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(*rot))


def fill_hidden(poses):
    """None (слот не используется) → поза СЛЕДУЮЩЕГО (иначе предыдущего) видимого кадра с масштабом 0: без прыжков из-под земли."""
    out = list(poses); nxt = None
    for i in range(len(out) - 1, -1, -1):
        if poses[i] is not None:
            nxt = poses[i]
        elif nxt is not None:
            out[i] = nxt[:6] + [0, 0, 0]
    prv = None
    for i in range(len(out)):
        if out[i] is not None:
            prv = out[i]
        elif prv is not None:
            out[i] = prv[:6] + [0, 0, 0]
    return [p if p is not None else [0, 0, -100000, 0, 0, 0, 0, 0, 0] for p in out]


LIN = unreal.MovieSceneKeyInterpolation.LINEAR


EPS9 = (0.3, 0.3, 0.3, 0.03, 0.03, 0.03, 0.001, 0.001, 0.001)


def lin_keys(col, must, eps):
    """кадры-ключи: линейная интерполяция между ними отличается от исходных значений не больше eps (06.12, экономия ключей)."""
    n = len(col)
    keys = [0]
    a = 0
    e = 1
    while e < n:
        ok = e not in must or e == a
        if ok and e - a > 1:
            va, ve = col[a], col[e]
            for j in range(a + 1, e):
                if abs(va + (ve - va) * (j - a) / (e - a) - col[j]) > eps:
                    ok = False; break
        if ok and e < n - 1:
            e += 1; continue
        if not ok and e - 1 > a:
            keys.append(e - 1); a = e - 1
            continue
        keys.append(e); a = e; e += 1
    return sorted(set(keys))


def key_channels(chs, rows, cuts=()):
    n = len(rows)
    for i, ch in enumerate(chs):
        col = [r[i] for r in rows]
        if max(col) - min(col) < 1e-4:
            ch.set_default(col[0]); continue
        eps = EPS9[i] if len(chs) == 9 else 0.01
        must = {0, n - 1} | set(cuts) | {c - 1 for c in cuts if c > 0}
        for f in lin_keys(col, must, eps):
            # линейные ключи: между ключами кривая не «гуляет»; на склейках — ключи по обе стороны
            ch.add_key(unreal.FrameNumber(f), col[f], interpolation=LIN)


def key_transform(seq, actor, poses, frames_n, cuts=()):
    """poses: [x,y,z, roll,pitch,yaw, sx,sy,sz] на кадр (None — спрятать)."""
    b = seq.add_possessable(actor)
    tr = b.add_track(unreal.MovieScene3DTransformTrack)
    sec = tr.add_section()
    sec.set_range(0, frames_n + 1)
    key_channels(sec.get_all_channels()[:9], fill_hidden(poses), cuts)
    return b


def key_prop(seq, comp, cls, prop, rows, frames_n, cuts=()):
    b = seq.add_possessable(comp)
    t = b.add_track(cls)
    t.set_property_name_and_path(prop, prop)
    sec = t.add_section(); sec.set_range(0, frames_n + 1)
    key_channels(sec.get_all_channels()[:len(rows[0])], rows, cuts)


def norm(n):
    return "".join(ch for ch in n.lower() if ch.isalnum())


def build():
    global FPS
    data = json.load(open(A["anim"]))
    FPS = int(data.get("fps", 30))
    if data.get("env"):   # сцена v2 (vehicle_prep) знает лучше: самолёт над сушей → земля
        A["env"] = data["env"]
    fkeys = sorted(data["frames"], key=int)
    frames = [data["frames"][k] for k in fkeys]
    N = len(frames)
    UNDER = [bool(fr.get("under")) for fr in frames]
    A["sub"] = any(UNDER)
    say(f"кадров {N}: {fkeys[0]}–{fkeys[-1]}; камера f0 {frames[0]['cam'][:6]}; самолёт f0 {frames[0]['jet'][:6]}")
    State["step"] = "importing"
    # пустой уровень без World Partition (шаблон OpenWorld стримит акторы по ячейкам → в -game самолёт/камера не грузятся)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level(MAP)
    say(f"new level {MAP}")
    src = unreal.InterchangeManager.create_source_data(A["glb"])
    p = unreal.ImportAssetParameters()
    p.is_automated = True
    unreal.InterchangeManager.get_interchange_manager_scripted().import_scene(PKG + "/", src, p)
    acts = EAS.get_all_level_actors()
    by = {a.get_actor_label(): a for a in acts}
    shots = [fr["shot"] for fr in frames]
    cuts = {i for i in range(1, N) if shots[i] != shots[i - 1]}
    say(f"actors {len(acts)}; jet {'JET' in by}; pools {[k for k in by if k.startswith('POOL_')][:12]}")
    # всё импортированное — Movable (Interchange ставит Static, а Sequencer статику не двигает)
    for a in acts:
        rc = a.get_editor_property("root_component")
        if rc:
            rc.set_mobility(unreal.ComponentMobility.MOVABLE)
        for c in a.get_components_by_class(unreal.SceneComponent):
            c.set_mobility(unreal.ComponentMobility.MOVABLE)
    # детали самолёта → к JET (Interchange не всегда сохраняет иерархию); JET в момент сборки в нуле — мир = относительное
    jetA = by.get("JET")
    if jetA:
        n_att = 0
        for a in acts:
            lb = a.get_actor_label()
            if a is jetA or lb.startswith(("POOL_", "TREE_", "land", "runway", "hangar", "terrain")) or a.get_attach_parent_actor():
                continue
            a.attach_to_actor(jetA, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD,
                              unreal.AttachmentRule.KEEP_WORLD, False)
            n_att += 1
        say(f"к JET прикреплено {n_att}")
    # окружение
    sun = spawn(unreal.DirectionalLight, (0, 0, 0), (-32, -120, 0))
    lc = sun.light_component
    lc.set_editor_property("intensity", float(A.get("sun_lux", 75000)))   # реальное солнце, экспозиция авто
    lc.set_editor_property("atmosphere_sun_light", True)
    spawn(unreal.SkyAtmosphere)
    try:
        spawn(unreal.VolumetricCloud)
    except Exception as e:  # noqa: BLE001
        say(f"cloud {e}")
    sky = spawn(unreal.SkyLight)
    sky.light_component.set_editor_property("real_time_capture", True)
    fog = spawn(unreal.ExponentialHeightFog)
    fog.component.set_editor_property("fog_density", 0.006)
    pp = spawn(unreal.PostProcessVolume)
    pp.set_editor_property("unbound", True)
    try:
        ps = pp.get_editor_property("settings")
        ps.set_editor_property("override_motion_blur_amount", True); ps.set_editor_property("motion_blur_amount", 0.0)
        ps.set_editor_property("override_bloom_intensity", True); ps.set_editor_property("bloom_intensity", 0.9)
        if A.get("sub"):   # 07.12: автоэкспозиция высветляла мглу под водой до ярко-голубого → экспозиция зафиксирована
            ev = float(A.get("sub_ev", 11.4))
            ps.set_editor_property("override_auto_exposure_min_brightness", True); ps.set_editor_property("auto_exposure_min_brightness", ev)
            ps.set_editor_property("override_auto_exposure_max_brightness", True); ps.set_editor_property("auto_exposure_max_brightness", ev)
        pp.set_editor_property("settings", ps)
    except Exception as e:  # noqa: BLE001
        say(f"pp {e}")
    # море
    plane = unreal.load_asset("/Engine/BasicShapes/Plane")
    sea = spawn(unreal.StaticMeshActor, (0, 0, 0))
    sea.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    sea.static_mesh_component.set_static_mesh(plane)
    sea.set_actor_scale3d(unreal.Vector(60000, 60000, 1))   # 60 км × 60 км, едет за камерой
    mat = terrain_material() if A.get("env") == "ground" and A.get("grass") else sea_material()
    if mat:
        sea.static_mesh_component.set_material(0, mat)
    if A.get("sub"):
        sea.static_mesh_component.set_editor_property("cast_shadow", False)   # под водой лодку освещает солнце
    # секвенция
    at = unreal.AssetToolsHelpers.get_asset_tools()
    seq = at.create_asset("JetSeq", PKG, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(FPS, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(N)
    # камера
    cam = spawn(unreal.CineCameraActor)
    cc = cam.get_cine_camera_component()
    fb = cc.get_editor_property("filmback")
    asp = float(A.get("w", 720)) / float(A.get("h", 1280))
    sh_ = float(A.get("sensor_h", 36.0))   # F-11F: 24 (как scene_real.py, sensor_fit VERTICAL); ue_video — прежние 36
    fb.set_editor_property("sensor_height", sh_)
    fb.set_editor_property("sensor_width", sh_ * asp)
    cc.set_editor_property("filmback", fb)
    fs = cc.get_editor_property("focus_settings")
    fs.set_editor_property("focus_method", unreal.CameraFocusMethod.DISABLE)
    cc.set_editor_property("focus_settings", fs)
    cc.set_editor_property("custom_near_clipping_plane", 2.0) if hasattr(cc, "custom_near_clipping_plane") else None
    cb = key_transform(seq, cam, [fr["cam"][:6] + [1, 1, 1] for fr in frames], N, cuts)
    # фокусное расстояние
    ccb = seq.add_possessable(cc)
    ft = ccb.add_track(unreal.MovieSceneFloatTrack)
    ft.set_property_name_and_path("CurrentFocalLength", "CurrentFocalLength")
    fsec = ft.add_section(); fsec.set_range(0, N + 1)
    fch = fsec.get_all_channels()[0]
    key_channels([fch], [[float(fr["lens"])] for fr in frames], cuts)
    # монтажная склейка на каждом плане: MRQ греет каждый план отдельно, TSR/Lumen не тянут историю через склейку
    cut = seq.add_track(unreal.MovieSceneCameraCutTrack)
    bid = seq.get_portable_binding_id(seq, cb) if hasattr(seq, "get_portable_binding_id") else seq.get_binding_id(cb)
    edges = [0] + sorted(cuts) + [N]
    for a_, b_ in zip(edges[:-1], edges[1:]):
        cs = cut.add_section(); cs.set_range(a_, b_); cs.set_camera_binding_id(bid)
    say(f"планов {len(edges) - 1}")
    if A.get("sub"):   # под водой (06.12): синяя муть, солнце слабее — ключи по кадрам
        try:
            fc = fog.component
            col0 = fc.get_editor_property("fog_inscattering_luminance")
            uc = A.get("uw_color", (0.012, 0.075, 0.07))
            key_prop(seq, fc, unreal.MovieSceneFloatTrack, "FogDensity", [[float(A.get("uw_fog", 0.25)) if u else 0.006] for u in UNDER], N, cuts)
            key_prop(seq, fc, unreal.MovieSceneColorTrack, "FogInscatteringLuminance",
                     [list(uc) + [1.0] if u else [col0.r, col0.g, col0.b, 1.0] for u in UNDER], N, cuts)
            try:   # небо (SkyAtmosphere) подмешивает свой голубой в туман — под водой глушим
                key_prop(seq, fc, unreal.MovieSceneColorTrack, "SkyAtmosphereAmbientContributionColorScale",
                         [[0.05, 0.12, 0.14, 1.0] if u else [1.0, 1.0, 1.0, 1.0] for u in UNDER], N, cuts)
                key_prop(seq, fc, unreal.MovieSceneColorTrack, "DirectionalInscatteringLuminance",
                         [[0.0, 0.0, 0.0, 1.0] if u else [0.0, 0.0, 0.0, 1.0] for u in UNDER], N, cuts)
            except Exception:  # noqa: BLE001
                say("uw sky " + traceback.format_exc()[-300:])
            key_prop(seq, lc, unreal.MovieSceneFloatTrack, "Intensity",
                     [[float(A.get("sun_lux", 75000)) * (0.45 if u else 1.0)] for u in UNDER], N, cuts)
            say(f"под водой кадров {sum(UNDER)}")
        except Exception:  # noqa: BLE001
            say("underwater " + traceback.format_exc()[-400:])
    # море следует за камерой по XY
    key_transform(seq, sea, [[round(fr["cam"][0] / 2000) * 2000, round(fr["cam"][1] / 2000) * 2000, -60, 0, 0, 0, 60000, 60000, 1] for fr in frames], N)
    # самолёт: свои StaticMeshActor-копии деталей на своём корне (импортированные Interchange-акторы Sequencer в -game не двигает)
    jetA = by.get("JET")
    if jetA:
        root = spawn(unreal.StaticMeshActor)
        root.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        root.set_actor_label("JetRoot")
        n = 0
        copies = []
        for a in acts:
            lb = a.get_actor_label()
            p_ = a.get_attach_parent_actor(); inside = False
            while p_:
                if p_ is jetA:
                    inside = True; break
                p_ = p_.get_attach_parent_actor()
            if not inside or not isinstance(a, unreal.StaticMeshActor):
                continue
            smc = a.static_mesh_component
            if not smc.static_mesh:
                continue
            c = EAS.spawn_actor_from_class(unreal.StaticMeshActor, a.get_actor_location(), a.get_actor_rotation())
            c.set_actor_scale3d(a.get_actor_scale3d())
            c.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
            c.static_mesh_component.set_static_mesh(smc.static_mesh)
            for mi, m in enumerate(smc.get_materials()):
                c.static_mesh_component.set_material(mi, m)
            c.attach_to_actor(root, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD,
                              unreal.AttachmentRule.KEEP_WORLD, False)
            c.set_actor_label("J_" + lb)
            a.set_actor_hidden_in_game(True)
            copies.append((lb, c))
            n += 1
        say(f"самолёт: {n} деталей на JetRoot")
        key_transform(seq, root, [fr["jet"] for fr in frames], N, cuts)
        parts = {norm(k): k for k in frames[0].get("parts", {})}
        ws = next((k for k in frames[0].get("parts", {}) if k.startswith("windshield")), None)
        nk = 0
        for lb, c in copies:
            k = parts.get(norm(lb))
            if norm(lb).startswith("wscrk") and ws:
                rows = [fr["parts"][ws][:6] + ([1, 1, 1] if fr.get("cracked") else [0, 0, 0]) for fr in frames]
            elif k and k == ws:
                rows = [fr["parts"][k][:6] + ([0, 0, 0] if fr.get("cracked") else [1, 1, 1]) for fr in frames]
            elif k:
                rows = [fr["parts"][k] for fr in frames]
            else:
                continue
            key_transform(seq, c, rows, N, cuts); nk += 1
        say(f"детали по кадрам: {nk} из {len(parts) + 1}")
        trk = {norm(x) for x in data.get("tracks") or []}
        for lb, c in copies:   # гусеницы: текстура бежит со скоростью танка (06.12)
            if norm(lb) in trk:
                for mi, m in enumerate(c.static_mesh_component.get_materials()):
                    tm = track_mat(m, float(data.get("track_speed", 5.0)))
                    if tm:
                        c.static_mesh_component.set_material(mi, tm)
    # пулы
    for pname in data.get("pool_names", {}):
        sample = by.get("POOL_" + pname)
        if not sample:
            continue
        smc = sample.get_components_by_class(unreal.StaticMeshComponent)
        if not smc:
            continue
        mesh = smc[0].static_mesh
        slots = max(len(fr["pools"].get(pname, [])) for fr in frames)
        sample.set_actor_hidden_in_game(True)
        if not slots:
            continue
        for k in range(slots):
            a = spawn(unreal.StaticMeshActor)
            a.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
            a.static_mesh_component.set_static_mesh(mesh)
            for mi, m in enumerate(smc[0].get_materials()):
                a.static_mesh_component.set_material(mi, fx_for(m) or m)
            a.static_mesh_component.set_editor_property("cast_shadow", pname not in ("spark", "smoke", "bsmoke", "smoke2", "fire", "dust", "line", "exh", "foam", "flash", "bubble", "snow", "shaft"))
            a.set_actor_label(f"S_{pname}_{k}")
            poses = []
            for fr in frames:
                lst = fr["pools"].get(pname, [])
                poses.append(lst[k] if k < len(lst) else None)
            key_transform(seq, a, poses, N, cuts)
        say(f"пул {pname}: {slots} слотов")
    # FX-материалы на деталях самолёта (форсаж, вспышки)
    for a in EAS.get_all_level_actors():
        if a.get_actor_label().startswith("J_") and isinstance(a, unreal.StaticMeshActor):
            for mi, m in enumerate(a.static_mesh_component.get_materials()):
                fx = fx_for(m)
                if fx:
                    a.static_mesh_component.set_material(mi, fx)
                    a.static_mesh_component.set_editor_property("cast_shadow", False)
    ground_mats(by)
    trees(data, frames, by, seq, N, cuts)
    unreal.EditorAssetLibrary.save_loaded_asset(seq)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    State["seq"] = seq
    try:   # проверка: прокрутить секвенцию в редакторе и посмотреть, где камера и самолёт
        LSE = unreal.LevelSequenceEditorBlueprintLibrary
        LSE.open_level_sequence(seq)
        LSE.set_current_time(N // 2)
        jr = next((a for a in EAS.get_all_level_actors() if a.get_actor_label() == "JetRoot"), None)
        say(f"CHECK f{N // 2}: cam {cam.get_actor_location().to_tuple()} {cam.get_actor_rotation().to_tuple()} jet "
            f"{jr.get_actor_location().to_tuple() if jr else None}; ожидалось cam {frames[N // 2]['cam'][:6]} jet {frames[N // 2]['jet'][:3]}")
        unreal.AutomationLibrary.take_high_res_screenshot(360, 640, A["out_dir"].rstrip("/") + "_check.png", camera=cam)
    except Exception as e:  # noqa: BLE001
        say(f"check fail {e}")
    say("build done")
    State["step"] = "render"


MEL = unreal.MaterialEditingLibrary
FX = {}


def _x(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def _c(a, b, pin=""):
    MEL.connect_material_expressions(a, "", b, pin)


def _const3(m, col, x, y):
    return _x(m, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(col[0], col[1], col[2], 1))


def _const(m, v, x, y):
    return _x(m, unreal.MaterialExpressionConstant, x, y, r=float(v))


def _mul(m, a, b, x, y):
    e = _x(m, unreal.MaterialExpressionMultiply, x, y); _c(a, e, "A"); _c(b, e, "B"); return e


def load_tex(png, name, normal=True):
    t = unreal.AssetImportTask()
    t.filename = png; t.destination_path = PKG; t.destination_name = name
    t.automated = True; t.save = True; t.replace_existing = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    tex = unreal.load_asset(PKG + "/" + name)
    if tex and normal:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
        unreal.EditorAssetLibrary.save_loaded_asset(tex)
    return tex


def sea_material():
    """Глубокое синее море: две карты нормалей волн (20 м и 90 м) по мировым координатам, медленно бегут."""
    try:
        at = unreal.AssetToolsHelpers.get_asset_tools()
        m = at.create_asset("M_Sea", PKG, unreal.Material, unreal.MaterialFactoryNew())
        gr = A.get("env") == "ground"
        c = _const3(m, (0.09, 0.08, 0.05) if gr else (0.0036, 0.028, 0.076), -400, -200)
        rgh = _const(m, 0.9 if gr else 0.2, -400, -100)
        if A.get("sub"):
            m.set_editor_property("two_sided", True)   # поверхность видна снизу
        if not gr:   # барашки: белые пятна по шуму (06.12: «зеркальная вода» у судьи)
            # 06.12 v2: редкие мелкие барашки (раньше — сплошные «льдины»)
            nz = _x(m, unreal.MaterialExpressionNoise, -1000, -500, scale=0.012, levels=3, output_min=0.0, output_max=1.0, turbulence=False)
            fm = _x(m, unreal.MaterialExpressionSubtract, -850, -500); _c(nz, fm, "A"); _c(_const(m, float(A.get("caps", 0.94)), -1000, -400), fm, "B")
            fm2 = _x(m, unreal.MaterialExpressionSaturate, -600, -500); _c(_mul(m, fm, _const(m, 1.5, -850, -400), -700, -500), fm2)
            lc = _x(m, unreal.MaterialExpressionLinearInterpolate, -300, -300); _c(c, lc, "A"); _c(_const3(m, (0.55, 0.6, 0.62), -450, -400), lc, "B"); _c(fm2, lc, "Alpha")
            c = lc
            lr = _x(m, unreal.MaterialExpressionLinearInterpolate, -300, -100); _c(rgh, lr, "A"); _c(_const(m, 0.7, -450, -150), lr, "B"); _c(fm2, lr, "Alpha")
            rgh = lr
        MEL.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)
        MEL.connect_material_property(_const(m, 0.6, -400, 0), "", unreal.MaterialProperty.MP_SPECULAR)
        tex = load_tex(A["waves"], "T_SeaWaves_N") if A.get("waves") and not gr else None
        if tex:
            wp = _x(m, unreal.MaterialExpressionWorldPosition, -1400, 200)
            rg = _x(m, unreal.MaterialExpressionComponentMask, -1250, 200, r=True, g=True, b=False, a=False); _c(wp, rg)
            tm = _x(m, unreal.MaterialExpressionTime, -1400, 450)
            ns = []
            for k, (tile, sp, st) in enumerate(((2400.0, (0.010, 0.004), 0.8), (9000.0, (-0.003, 0.006), 1.1), (700.0, (0.02, -0.01), 0.45))):
                uv = _mul(m, rg, _const(m, 1.0 / tile, -1250, 300 + k * 150), -1100, 200 + k * 150)
                pan = _mul(m, tm, _x(m, unreal.MaterialExpressionConstant2Vector, -1250, 380 + k * 150, r=sp[0], g=sp[1]), -1100, 280 + k * 150)
                ad = _x(m, unreal.MaterialExpressionAdd, -950, 200 + k * 150); _c(uv, ad, "A"); _c(pan, ad, "B")
                ts = _x(m, unreal.MaterialExpressionTextureSample, -800, 200 + k * 150, texture=tex,
                        sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
                _c(ad, ts, "UVs")
                ns.append(_mul(m, ts, _x(m, unreal.MaterialExpressionConstant3Vector, -800, 300 + k * 150,
                                          constant=unreal.LinearColor(st, st, 1, 1)), -600, 200 + k * 150))
            s1 = _x(m, unreal.MaterialExpressionAdd, -450, 250); _c(ns[0], s1, "A"); _c(ns[1], s1, "B")
            s2 = _x(m, unreal.MaterialExpressionAdd, -350, 300); _c(s1, s2, "A"); _c(ns[2], s2, "B")
            nn = _x(m, unreal.MaterialExpressionNormalize, -250, 300); _c(s2, nn)
            MEL.connect_material_property(nn, "", unreal.MaterialProperty.MP_NORMAL)
        MEL.recompile_material(m)
        unreal.EditorAssetLibrary.save_loaded_asset(m)
        return m
    except Exception as e:  # noqa: BLE001
        say(f"sea material {traceback.format_exc()[-400:]}")
        return None


# эффекты: имя материала Blender → (вид, цвет, сила/плотность)
FXDEF = {
    "tracer": ("emit", (1.0, 0.25, 0.06), 60000), "tracercore": ("emit", (1.0, 0.62, 0.3), 90000),
    "spark": ("emit", (1.0, 0.6, 0.2), 70000), "flash": ("emit", (1.0, 0.55, 0.15), 50000),
    "abin": ("emit", (1.0, 0.85, 0.5), 60000), "about": ("emit", (1.0, 0.45, 0.12), 35000),
    "fire": ("fire", (1.0, 0.32, 0.04), 30000),
    "smoke": ("smoke", (0.48, 0.48, 0.48), 0.75), "smoke2": ("smoke", (0.16, 0.155, 0.15), 0.55),
    "bsmoke": ("smoke", (0.018, 0.016, 0.015), 0.9), "dust": ("smoke", (0.3, 0.26, 0.19), 0.35),
    "debris": ("solid", (0.05, 0.055, 0.06), 0.5),
    "nozzle": ("emit", (1.0, 0.42, 0.1), 5000), "rocketflame": ("emit", (1.0, 0.7, 0.35), 40000),
    "exh": ("smoke", (0.3, 0.3, 0.31), 0.42), "propdisc": ("smoke", (0.06, 0.06, 0.06), 0.45), "foam": ("smoke", (0.92, 0.94, 0.96), 0.85),
    "bubble": ("smoke", (0.8, 0.9, 0.95), 0.55), "snow": ("smoke", (0.55, 0.66, 0.62), 0.6),
    "shaft": ("smoke", (0.75, 0.95, 1.0), 0.035),
}


def _soft(m, x, y, expo=1.2):
    """мягкий шар: 1 в центре сферы, 0 на краю (по Френелю) × шум по мировым координатам."""
    fr_ = _x(m, unreal.MaterialExpressionFresnel, x, y, exponent=expo, base_reflect_fraction=0.0)
    om = _x(m, unreal.MaterialExpressionOneMinus, x + 150, y); _c(fr_, om)
    nz = _x(m, unreal.MaterialExpressionNoise, x, y + 120, scale=0.012, levels=4, output_min=0.15, output_max=1.0, turbulence=True)
    return _mul(m, om, nz, x + 300, y + 60)


def mk_fx(key):
    if key in FX:
        return FX[key]
    kind, col, k = FXDEF[key]
    at = unreal.AssetToolsHelpers.get_asset_tools()
    m = at.create_asset("FX_" + key, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if kind == "solid":   # обломки: тонкие осколки — две стороны, тёмный металл
        m.set_editor_property("two_sided", True)
        MEL.connect_material_property(_const3(m, col, -500, 0), "", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(_const(m, 0.6, -500, 120), "", unreal.MaterialProperty.MP_METALLIC)
        MEL.connect_material_property(_const(m, k, -500, 240), "", unreal.MaterialProperty.MP_ROUGHNESS)
    elif kind in ("emit", "fire"):
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
        m.set_editor_property("two_sided", True)
        em = _const3(m, tuple(c * k for c in col), -500, 0)
        if kind == "fire":
            em = _mul(m, em, _soft(m, -900, 150, 1.6), -300, 0)
        MEL.connect_material_property(em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    else:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        try:
            m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
        except Exception:  # noqa: BLE001
            pass
        MEL.connect_material_property(_const3(m, col, -500, 0), "", unreal.MaterialProperty.MP_BASE_COLOR)
        op = _mul(m, _soft(m, -900, 150, 1.1), _const(m, k, -500, 300), -300, 200)
        df = _x(m, unreal.MaterialExpressionDepthFade, -150, 200, fade_distance_default=80.0); _c(op, df, "Opacity")
        MEL.connect_material_property(df, "", unreal.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(m)
    unreal.EditorAssetLibrary.save_loaded_asset(m)
    FX[key] = m
    return m


def fx_for(mat):
    if not mat:
        return None
    nm = norm(mat.get_name())
    for pre in ("mi", "m"):
        if nm.startswith(pre) and nm[len(pre):] in FXDEF:
            nm = nm[len(pre):]; break
    if nm not in FXDEF:
        return None
    try:
        return mk_fx(nm)
    except Exception:  # noqa: BLE001
        say("fx " + nm + " " + traceback.format_exc()[-300:])
        return None


def _hism_actor(label):
    """Актор с HISM-компонентом (через SubobjectDataSubsystem — компонент сохраняется в уровне)."""
    a = spawn(unreal.StaticMeshActor)
    a.set_actor_label(label)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    hs = sds.k2_gather_subobject_data_for_instance(a)
    prm = unreal.AddNewSubobjectParams(parent_handle=hs[0], new_class=unreal.HierarchicalInstancedStaticMeshComponent,
                                       blueprint_context=None)
    h, fail = sds.add_new_subobject(prm)
    comp = None
    try:
        comp = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
    except Exception:  # noqa: BLE001
        comp = None
    if comp is None:
        cs = a.get_components_by_class(unreal.HierarchicalInstancedStaticMeshComponent)
        comp = cs[0] if cs else None
    return a, comp


def tex_of(m):
    """первая текстура импортированного материала (Interchange glTF → MaterialInstanceConstant)."""
    try:   # 06.12: цвет, не карта нормалей/шероховатости (иначе гусеницы синие)
        best = None
        for tp in m.get_editor_property("texture_parameter_values"):
            v = tp.get_editor_property("parameter_value")
            if not v:
                continue
            nm = str(tp.get_editor_property("parameter_info").get_editor_property("name")).lower()
            if any(w in nm for w in ("base", "color", "colour", "albedo", "diffuse")):
                return v
            if best is None and not any(w in nm for w in ("normal", "rough", "metal", "occlu", "orm", "emiss", "spec")):
                best = v
        return best
    except Exception:  # noqa: BLE001
        pass
    return None


TEXM = {}


def tex_mat(name, tex, masked=False, tile_cm=0.0, tint=(1, 1, 1), rough=0.9):
    """свой материал по текстуре: ёлки — маска по альфе, две стороны; земля — UV по мировым координатам."""
    if name in TEXM:
        return TEXM[name]
    at = unreal.AssetToolsHelpers.get_asset_tools()
    m = at.create_asset(name, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if masked:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
    ts = _x(m, unreal.MaterialExpressionTextureSample, -500, 0, texture=tex) if tex else None
    if ts and tile_cm:
        wp = _x(m, unreal.MaterialExpressionWorldPosition, -1000, 0)
        rg = _x(m, unreal.MaterialExpressionComponentMask, -850, 0, r=True, g=True, b=False, a=False); _c(wp, rg)
        _c(_mul(m, rg, _const(m, 1.0 / tile_cm, -850, 100), -700, 0), ts, "UVs")
    col = _mul(m, ts, _const3(m, tint, -500, 200), -300, 0) if ts else _const3(m, tint, -300, 0)
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(_const(m, rough, -300, 150), "", unreal.MaterialProperty.MP_ROUGHNESS)
    if masked and ts:
        MEL.connect_material_property(ts, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    MEL.recompile_material(m)
    unreal.EditorAssetLibrary.save_loaded_asset(m)
    TEXM[name] = m
    return m


def track_mat(m, speed):
    tex = tex_of(m) if m else None
    key = "M_track_" + (tex.get_name() if tex else "none")
    if key in TEXM:
        return TEXM[key]
    try:
        at = unreal.AssetToolsHelpers.get_asset_tools()
        mm = at.create_asset(key, PKG, unreal.Material, unreal.MaterialFactoryNew())
        tc = _x(mm, unreal.MaterialExpressionTextureCoordinate, -900, 0)
        pn = _x(mm, unreal.MaterialExpressionPanner, -700, 0, speed_x=0.0, speed_y=float(A.get("track_uv", 0.35)) * speed / 5.0)
        _c(tc, pn, "Coordinate")
        if tex:
            ts = _x(mm, unreal.MaterialExpressionTextureSample, -500, 0, texture=tex); _c(pn, ts, "UVs")
            MEL.connect_material_property(_mul(mm, ts, _const3(mm, (0.45, 0.43, 0.4), -500, 150), -300, 0), "",
                                          unreal.MaterialProperty.MP_BASE_COLOR)
        else:
            nz = _x(mm, unreal.MaterialExpressionNoise, -500, 0, scale=0.05, output_min=0.02, output_max=0.08)
            MEL.connect_material_property(nz, "", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(_const(mm, 0.6, -300, 200), "", unreal.MaterialProperty.MP_METALLIC)
        MEL.connect_material_property(_const(mm, 0.7, -300, 300), "", unreal.MaterialProperty.MP_ROUGHNESS)
        MEL.recompile_material(mm)
        unreal.EditorAssetLibrary.save_loaded_asset(mm)
        TEXM[key] = mm
        return mm
    except Exception:  # noqa: BLE001
        say("track mat " + traceback.format_exc()[-300:])
        return None


TERR = {}


def terrain_material():
    """земля техники (06.12): трава + лесная подстилка по мировым UV, пятна полей/перелесков по шуму."""
    if "m" in TERR:
        return TERR["m"]
    try:
        at = unreal.AssetToolsHelpers.get_asset_tools()
        m = at.create_asset("M_Terrain", PKG, unreal.Material, unreal.MaterialFactoryNew())
        wp = _x(m, unreal.MaterialExpressionWorldPosition, -1600, 0)
        rg = _x(m, unreal.MaterialExpressionComponentMask, -1450, 0, r=True, g=True, b=False, a=False); _c(wp, rg)
        tl = float(A.get("tile_cm", 600.0))
        cols = []
        for k, (key, tile) in enumerate((("grass", tl), ("dirt", tl * 1.7))):
            tex = load_tex(A[key], "T_" + key, normal=False) if A.get(key) else None
            if not tex:
                cols.append(_const3(m, (0.08, 0.09, 0.04), -900, k * 200)); continue
            ts = _x(m, unreal.MaterialExpressionTextureSample, -900, k * 200, texture=tex)
            _c(_mul(m, rg, _const(m, 1.0 / tile, -1300, 100 + k * 200), -1100, k * 200), ts, "UVs")
            cols.append(ts)
        nz = _x(m, unreal.MaterialExpressionNoise, -900, 500, scale=float(A.get("patch", 0.00025)), levels=3,
                output_min=0.0, output_max=1.0, turbulence=False)
        sm = _x(m, unreal.MaterialExpressionSmoothStep, -700, 500); _c(nz, sm, "Value")
        sm.set_editor_property("const_min", 0.42); sm.set_editor_property("const_max", 0.58)
        lc = _x(m, unreal.MaterialExpressionLinearInterpolate, -500, 100); _c(cols[0], lc, "A"); _c(cols[1], lc, "B"); _c(sm, lc, "Alpha")
        nz2 = _x(m, unreal.MaterialExpressionNoise, -900, 700, scale=float(A.get("patch", 0.00025)) * 0.25, levels=2,
                 output_min=0.7, output_max=1.15, turbulence=False)
        col = _mul(m, _mul(m, lc, nz2, -350, 200), _const3(m, A.get("tint", (0.85, 0.9, 0.75)), -500, 350), -200, 200)
        MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(_const(m, 0.95, -300, 450), "", unreal.MaterialProperty.MP_ROUGHNESS)
        MEL.recompile_material(m)
        unreal.EditorAssetLibrary.save_loaded_asset(m)
        TERR["m"] = m
        return m
    except Exception:  # noqa: BLE001
        say("terrain mat " + traceback.format_exc()[-400:])
        return None


def ground_mats(by):
    """земля и полоса: в glb узлы Blender не переносятся (белая земля) — свои материалы с текстурой по мировым UV."""
    if by.get("terrain") and A.get("grass"):
        tm = terrain_material()
        for c in by["terrain"].get_components_by_class(unreal.StaticMeshComponent):
            if tm:
                c.set_material(0, tm)
        say("материал terrain")
        try:   # отладка «танк висит» (06.12): где рельеф и не упрощён ли он
            o_, e_ = by["terrain"].get_actor_bounds(False)
            sm_ = by["terrain"].get_components_by_class(unreal.StaticMeshComponent)[0].static_mesh
            ns_ = sm_.get_editor_property("nanite_settings")
            say(f"TERRAIN loc {by['terrain'].get_actor_location().to_tuple()} bounds o {o_.to_tuple()} e {e_.to_tuple()} "
                f"nanite {ns_.get_editor_property('enabled')} lods {sm_.get_num_lods()}")
        except Exception:  # noqa: BLE001
            say("terrain dbg " + traceback.format_exc()[-200:])
    for lb, tile, tint in (("land", 550.0, (0.3, 0.34, 0.17)), ("runway", 1250.0, (0.8, 0.8, 0.8))):
        a = by.get(lb)
        if not a:
            continue
        smc = a.get_components_by_class(unreal.StaticMeshComponent)
        if not smc:
            continue
        tex = tex_of(smc[0].get_materials()[0]) if smc[0].get_materials() else None
        try:
            m = tex_mat("M_" + lb, tex, False, tile, tint if tex else (0.12, 0.11, 0.07), 0.95)
            smc[0].set_material(0, m)
            say(f"материал {lb}: текстура {tex.get_name() if tex else None}")
        except Exception:  # noqa: BLE001
            say("ground mat " + traceback.format_exc()[-300:])


TREEM = {}


def trees(data, frames, by, seq, N, cuts):
    tr = data.get("trees") or {}
    if not tr:
        return
    done_m, n = set(), 0
    for me, poses in tr.items():
        smp = by.get("TREE_" + me)
        if not smp:
            say(f"нет образца TREE_{me}"); continue
        smc = smp.get_components_by_class(unreal.StaticMeshComponent)[0]
        mesh = smc.static_mesh
        mats = [tex_mat("M_" + me, tex_of(m), True) if tex_of(m) else m for m in smc.get_materials()]
        say(f"ёлка {me}: текстуры {[tex_of(m).get_name() if tex_of(m) else None for m in smc.get_materials()]}")
        TREEM[me] = mats
        smp.set_actor_hidden_in_game(True)
        a, comp = _hism_actor("Trees_" + me)
        if comp is None:
            say("HISM не создан — деревья пропущены"); return
        comp.set_static_mesh(mesh)
        for mi, m in enumerate(mats):
            comp.set_material(mi, m)
        comp.set_editor_property("cast_shadow", True)
        xs = [unreal.Transform(unreal.Vector(p[0], p[1], p[2]), unreal.Rotator(p[3], p[4], p[5]), unreal.Vector(p[6], p[7], p[8]))
              for p in poses]
        comp.add_instances(xs, False, True)
        n += len(xs)
    say(f"деревья: {n} инстансов в {len(tr)} HISM")
    # падающие деревья у места крушения — отдельные акторы с ключами
    ctm = data.get("ct_mesh") or []
    for k, me in enumerate(ctm):
        smp = by.get("TREE_" + me)
        if not smp:
            continue
        smc = smp.get_components_by_class(unreal.StaticMeshComponent)[0]
        a = spawn(unreal.StaticMeshActor)
        a.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        a.static_mesh_component.set_static_mesh(smc.static_mesh)
        for mi, m in enumerate(TREEM.get(me) or smc.get_materials()):
            a.static_mesh_component.set_material(mi, m)
        a.set_actor_label(f"CT_{k}")
        key_transform(seq, a, [fr["ct"][k] if fr.get("ct") else None for fr in frames], N, cuts)


def render():
    State["step"] = "saving"   # один раз: quit_editor срабатывает не сразу, а тики идут дальше
    """Сохраняем конфиг MRQ как ассет; рендерит отдельный процесс (-game -LevelSequence -MoviePipelineConfig) — его запускает ue_engine."""
    at = unreal.AssetToolsHelpers.get_asset_tools()
    cfg = at.create_asset("MRQ", PKG, unreal.MoviePipelinePrimaryConfig, None) or unreal.load_asset(PKG + "/MRQ")
    if not cfg:
        return
    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.set_editor_property("output_directory", unreal.DirectoryPath(A["out_dir"]))
    out.set_editor_property("file_name_format", "f_{frame_number}")
    out.set_editor_property("output_resolution", unreal.IntPoint(int(A.get("w", 720)), int(A.get("h", 1280))))
    out.set_editor_property("zero_pad_frame_numbers", 4)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.set_editor_property("engine_warm_up_count", int(A.get("warmup", 32)))
    aa.set_editor_property("render_warm_up_frames", True)
    if A.get("cvars"):
        cv = cfg.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
        cv.set_editor_property("start_console_commands", A["cvars"])
    unreal.EditorAssetLibrary.save_loaded_asset(cfg)
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)   # меши/материалы Interchange — на диск, иначе в -game их нет
    unreal.EditorAssetLibrary.save_directory(PKG, only_if_is_dirty=False, recursive=True)
    say(f"RENDERARGS {MAP} {State['seq'].get_path_name()} {cfg.get_path_name()}")
    done(True, "build")


def tick(dt):
    try:
        State["t"] += dt
        st = State["step"]
        if st == "start" and State["t"] > 10:
            build()
        elif st == "render":
            render()
        elif st == "rendering" and State["t"] > 4 * 3600:
            done(False, "рендер дольше 4 ч")
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        done(False, "исключение")


State["h"] = unreal.register_slate_post_tick_callback(tick)
say("jet start")
