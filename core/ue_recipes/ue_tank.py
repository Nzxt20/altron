"""Unreal Engine: сцена из tank_prep.glb → Level Sequence → Movie Render Queue (05.12, чат mcp-apps).
Запуск в редакторе: UnrealEditor <proj> -ExecutePythonScript=ue_tank.py  (env ALTRON_ARGS — JSON)
ALTRON_ARGS: {"glb": ..., "out_dir": папка кадров, "mode": "all"|"build"|"render", "w": 720, "h": 1280, "fps": 24,
              "frames": 192, "warmup": 24}
Работает по тикам редактора (импорт Interchange асинхронный), в конце сам закрывает редактор. Лог: строки «UETANK …».
"""
import json
import os
import traceback

import unreal

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
PKG = "/Game/" + (A.get("pkg") or "Tank")   # своя папка на каждый клип: удаление старой роняет UE (WorldPartition)
MAP = PKG + "/Map"
MODE = A.get("mode", "all")
FPS = int(A.get("fps", 24))
NF = int(A.get("frames", 192))
EAL = unreal.EditorAssetLibrary
ELL = unreal.EditorLevelLibrary
State = {"step": "start", "t": 0, "seq": None, "exec": None}


def say(m):
    unreal.log_warning("UETANK " + str(m))


def done(ok, msg=""):
    say(("OK " if ok else "FAIL ") + msg)
    try:
        unreal.unregister_slate_post_tick_callback(State["h"])
    except Exception:  # noqa: BLE001
        pass
    unreal.SystemLibrary.quit_editor()


def actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0)):
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).spawn_actor_from_class(
        cls, unreal.Vector(*loc), unreal.Rotator(*rot))


def find_seq():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    for a in reg.get_assets_by_path(PKG, recursive=True):
        if str(a.asset_class_path.asset_name) == "LevelSequence":
            return unreal.load_asset(str(a.package_name))
    return None


def build_start():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    # new_level на старте редактора роняет UE 5.8 (MassEntitySubsystem держит старый мир) — строим в текущем мире
    State["step"] = "importing"
    src = unreal.InterchangeManager.create_source_data(A["glb"])
    p = unreal.ImportAssetParameters()
    p.is_automated = True
    mgr = unreal.InterchangeManager.get_interchange_manager_scripted()
    ok = mgr.import_scene(PKG + "/", src, p)
    say(f"import_scene {ok}")
    State["step"] = "wait_import"


def setup():
    seq = find_seq()
    if not seq:
        return done(False, "нет LevelSequence после импорта glb")
    acts = actors()
    say(f"actors {len(acts)}, seq {seq.get_path_name()}")
    # свет и небо
    sun = spawn(unreal.DirectionalLight, (0, 0, 1000), (-38, 35, 0))
    sun.light_component.set_editor_property("intensity", float(A.get("sun_lux", 75000)))   # реальное солнце, экспозиция авто
    sun.light_component.set_editor_property("atmosphere_sun_light", True)
    spawn(unreal.SkyAtmosphere)
    sky = spawn(unreal.SkyLight)
    sky.light_component.set_editor_property("real_time_capture", True)
    fog = spawn(unreal.ExponentialHeightFog)
    fog.component.set_editor_property("fog_density", 0.01)
    pp = spawn(unreal.PostProcessVolume)
    pp.set_editor_property("unbound", True)
    # камера: из glb (CineCamera/Camera) — кадр 9:16, без расфокуса
    cam_b = None
    for b in seq.get_bindings():
        nm = str(b.get_display_name())
        if "Camera" in nm:
            cam_b = b
    cam = next((a for a in acts if a.get_components_by_class(unreal.CameraComponent)), None)
    ccs = cam.get_components_by_class(unreal.CineCameraComponent) if cam else []
    if ccs:
        cc = ccs[0]
        fb = cc.get_editor_property("filmback")
        fb.set_editor_property("sensor_width", 20.25)
        fb.set_editor_property("sensor_height", 36.0)
        cc.set_editor_property("filmback", fb)
        fs = cc.get_editor_property("focus_settings")
        fs.set_editor_property("focus_method", unreal.CameraFocusMethod.DISABLE)
        cc.set_editor_property("focus_settings", fs)
    say(f"camera actor {cam.get_name() if cam else None} {cam.get_class().get_name() if cam else ''}, binding {cam_b.get_display_name() if cam_b else None}")
    # диагностика: кто держит камеру, где она, какие привязки в секвенции
    for a in acts:
        comps = a.get_components_by_class(unreal.CameraComponent)
        if comps:
            c = comps[0]
            say(f"camcomp on {a.get_name()} {a.get_class().get_name()} loc {c.get_world_location()} rot {c.get_world_rotation()}")
    say("bindings: " + ", ".join(f"{b.get_display_name()}[{len(b.get_tracks())}]" for b in seq.get_bindings()[:12]) + f" … всего {len(seq.get_bindings())}")
    say("lights: " + ", ".join(a.get_class().get_name() for a in acts if "Light" in a.get_class().get_name() or "Sky" in a.get_class().get_name()))
    # частота и диапазон
    seq.set_display_rate(unreal.FrameRate(FPS, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(NF)
    if A.get("anim"):
        key_anim(seq, acts)
    # склейка камеры
    if cam_b:
        cut = seq.add_track(unreal.MovieSceneCameraCutTrack)
        sec = cut.add_section()
        sec.set_range(0, NF)
        try:
            bid = seq.get_portable_binding_id(seq, cam_b)
        except Exception:  # noqa: BLE001
            bid = seq.get_binding_id(cam_b)
        sec.set_camera_binding_id(bid)
    else:
        return done(False, "камера не найдена в Level Sequence")
    EAL.save_loaded_asset(seq)
    unreal.EditorLoadingAndSavingUtils.save_map(unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world(), MAP)
    State["seq"] = seq
    say("build done")
    if MODE == "build":
        return done(True, "build")
    State["step"] = "render"


def key_anim(seq, acts):
    """Ключи из <glb>_anim.json (Blender посчитал траки/катки/танк покадрово) → Transform-треки Level Sequence."""
    data = json.load(open(A["anim"]))
    objs = data["objects"]
    by = {a.get_actor_label(): a for a in acts}
    miss, n = [], 0
    for name, v in objs.items():
        a = by.get(name)
        if not a:
            miss.append(name); continue
        par = a.get_attach_parent_actor()
        poses = v["local"] if par else v["world"]
        b = seq.add_possessable(a)
        tr = b.add_track(unreal.MovieScene3DTransformTrack)
        sec = tr.add_section()
        sec.set_range(0, len(poses) + 1)
        ch = sec.get_all_channels()   # loc x,y,z · rot roll,pitch,yaw · scale x,y,z
        for i in range(6):
            col = [p[i] for p in poses]
            if max(col) - min(col) < 1e-3:
                ch[i].set_default(col[0]); continue
            for f, val in enumerate(col):
                ch[i].add_key(unreal.FrameNumber(f), val)
        for i in range(6, 9):
            ch[i].set_default(1.0)
        n += 1
    say(f"anim: {n} объектов с ключами, нет в сцене {len(miss)} {miss[:5]}; пример меток {list(by)[:6]}")


def render():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if MODE == "render":
        les.load_level(MAP)
    seq = State["seq"] or find_seq()
    qs = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    q = qs.get_queue()
    q.delete_all_jobs()
    variants = [("", [])]
    if A.get("debug"):   # отладка чёрных кадров: снимок вьюпорта + вариант без Lumen/VSM
        try:
            cam = next((a for a in actors() if a.get_components_by_class(unreal.CameraComponent)), None)
            unreal.AutomationLibrary.take_high_res_screenshot(720, 1280, A["out_dir"] + "/viewport.png", camera=cam)
            say("viewport screenshot requested")
        except Exception as e:  # noqa: BLE001
            say(f"screenshot fail {e}")
        variants.append(("nolumen", ["r.DynamicGlobalIlluminationMethod 0", "r.ReflectionMethod 0", "r.Shadow.Virtual.Enable 0"]))
    for tag, cvars in variants:
        make_job(q, seq, tag, cvars)
    ex = qs.render_queue_with_executor(unreal.MoviePipelineNewProcessExecutor if A.get("executor", "new") == "new" else unreal.MoviePipelinePIEExecutor)   # PIE на Mac даёт чёрные кадры
    State["exec"] = ex

    def fin(executor, ok):
        done(bool(ok), "render " + A["out_dir"])
    ex.on_executor_finished_delegate.add_callable(fin)
    State["step"] = "rendering"
    say("render started")


def make_job(q, seq, tag, cvars):
    job = q.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.set_editor_property("map", unreal.SoftObjectPath(MAP))
    job.set_editor_property("sequence", unreal.SoftObjectPath(seq.get_path_name()))
    cfg = job.get_configuration()
    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.set_editor_property("output_directory", unreal.DirectoryPath(A["out_dir"] + ("/" + tag if tag else "")))
    out.set_editor_property("file_name_format", "f_{frame_number}")
    out.set_editor_property("output_resolution", unreal.IntPoint(int(A.get("w", 720)), int(A.get("h", 1280))))
    out.set_editor_property("use_custom_frame_rate", True)
    out.set_editor_property("output_frame_rate", unreal.FrameRate(FPS, 1))
    out.set_editor_property("zero_pad_frame_numbers", 4)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_JPG)
    if A.get("png"):
        cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.set_editor_property("engine_warm_up_count", int(A.get("warmup", 24)))
    aa.set_editor_property("use_camera_cut_for_warm_up", False)
    aa.set_editor_property("render_warm_up_frames", True)
    if cvars:
        cv = cfg.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
        cv.set_editor_property("start_console_commands", cvars)


def tick(dt):
    try:
        State["t"] += dt
        st = State["step"]
        if st == "start":
            if State["t"] < 10:   # редактор ещё грузит пакеты — Interchange в это время падает
                return
            if MODE == "render":
                State["step"] = "render"
            else:
                build_start()
        elif st == "wait_import":
            if find_seq() and len(actors()) > 50 and State["t"] > 5:
                State["step"] = "settle"; State["t0"] = State["t"]
            elif State["t"] > 900:
                done(False, "импорт не закончился за 15 мин")
        elif st == "settle":
            if State["t"] - State["t0"] > 5:
                State["step"] = "setup_run"; setup()
        elif st == "render":
            render()
        elif st == "rendering" and State["t"] > 4 * 3600:
            done(False, "рендер дольше 4 ч")
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        done(False, "исключение")


State["h"] = unreal.register_slate_post_tick_callback(tick)
say(f"start mode={MODE}")
