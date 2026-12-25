import time
import math
import csv
import krpc
import traceback

conn = krpc.connect(name='Luna-9 Full Logger')
sc = conn.space_center
print("ожидание ракеты на старте")
while sc.active_vessel is None:
    time.sleep(0.5)

kerbin = sc.bodies['Kerbin']
mun = sc.bodies['Mun']
G0 = 9.80665

def V():
    return sc.active_vessel

def safe(fn, default=float('nan')):
    try:
        return fn()
    except Exception:
        return default

def altitude():     return V().flight().mean_altitude
def surface_alt():  return V().flight().surface_altitude
def apoapsis():     return V().orbit.apoapsis_altitude
def periapsis():    return V().orbit.periapsis_altitude
def orbit_body():   return V().orbit.body
def mun_speed():    return V().flight(mun.reference_frame).speed

def set_warp(factor):
    if sc.rails_warp_factor != factor:
        sc.rails_warp_factor = factor

RAILS_RATE = [1, 5, 10, 50, 100, 1000, 10000, 100000]
PHYS_WARP = 0

def coast_warp(threshold):
    d = surface_alt() - threshold
    spd = max(mun_speed(), 1.0)
    d -= spd * 20.0
    best = 0
    for i in range(1, 8):
        if RAILS_RATE[i] * spd < d:
            best = i
    best = min(best, sc.maximum_rails_warp_factor)
    set_warp(best)

def set_phys(f):
    if sc.rails_warp_factor == 0 and sc.physics_warp_factor != f:
        sc.physics_warp_factor = f

def stage_out_of_fuel():
    return any(e.active and not e.has_fuel for e in V().parts.engines)

f_tel = open('luna9_telemetry_full.csv', 'w', newline='', encoding='utf-8-sig')
w_tel = csv.writer(f_tel)
RES = ['LiquidFuel', 'Oxidizer', 'SolidFuel', 'MonoPropellant', 'ElectricCharge']
HEADER = ['Время UT (с)', 'T+ от старта (с)', 'MET (с)', 'Тело', 'Этап',
          'Высота над поверхностью (м)', 'Высота над уровнем моря (м)',
          'Скорость поверхн. (м/с)', 'Вертикальная скорость (м/с)', 'Горизонтальная скорость (м/с)',
          'Орбитальная скорость (м/с)', 'Апоцентр (м)', 'Перицентр (м)', 'Эксцентриситет',
          'Наклонение (град)', 'Период (с)', 'До апоцентра (с)', 'До перицентра (с)',
          'Масса (кг)', 'Сухая масса (кг)', 'Тяга (Н)', 'Макс. тяга (Н)', 'Доступная тяга (Н)',
          'Isp текущий (с)', 'Isp вакуум (с)', 'Дроссель', 'ТВР (тяга/вес)',
          'Δv остаток по Циолковскому (м/с)',
          'Перегрузка (g)', 'Скор. напор q (Па)', 'Число Маха', 'Плотность атмосферы (кг/м3)',
          'Статич. давление (Па)', 'Сопротивление (Н)', 'Подъёмная сила (Н)', 'Угол атаки (град)',
          'Тангаж', 'Курс', 'Крен', 'Широта', 'Долгота',
          'Ступень (текущая)', 'Число деталей', 'SAS', 'RCS', 'Warp'] + \
         [r + ' (ед.)' for r in RES]
w_tel.writerow(HEADER)

f_ev = open('luna9_events.csv', 'w', newline='', encoding='utf-8-sig')
w_ev = csv.writer(f_ev)
w_ev.writerow(['Время UT (с)', 'T+ (с)', 'Событие', 'Этап', 'Высота (м)', 'Скорость (м/с)',
               'Масса до (кг)', 'Масса после (кг)', 'Деталей до', 'Деталей после',
               'Тяга после (Н)', 'LiquidFuel после', 'Oxidizer после', 'SolidFuel после'])

t0 = sc.ut
stats = dict(max_speed=0, max_speed_alt=0, max_g=0, max_q=0, max_q_alt=0, max_mach=0,
             max_alt_atm=0, min_mass=1e18, max_mass=0, touchdown_speed=None,
             touchdown_ut=None, ascent_end_ut=None, orbit_ut=None, soi_ut=None, land_ut=None,
             mass_start=None, mass_orbit=None, mass_mun_entry=None, mass_end=None)

def snapshot_mass():
    return safe(lambda: V().mass, float('nan'))

def log_light(stage_name):
    try:
        v = V()
        orb = v.orbit
        body = orb.body
        ut = sc.ut
        row = [''] * len(HEADER)
        row[0] = round(ut, 2)
        row[1] = round(ut - t0, 2)
        row[3] = "Луна (Муна)" if body.name == "Mun" else ("Кербин" if body.name == "Kerbin" else body.name)
        row[4] = stage_name
        row[5] = round(v.flight().surface_altitude, 1)
        row[7] = round(v.flight(body.reference_frame).speed, 2)
        row[11] = round(orb.apoapsis_altitude, 1)
        row[12] = round(orb.periapsis_altitude, 1)
        row[18] = round(v.mass, 1)
        row[45] = sc.rails_warp_factor
        w_tel.writerow(row)
    except Exception:
        pass

def log_data(stage_name):
    if sc.rails_warp_factor > 0:
        log_light(stage_name)
        return
    v = V()
    fl = v.flight(v.orbit.body.reference_frame)
    fl_mun = None
    try:
        orb = v.orbit
        body = orb.body
        spd_surf = v.flight(body.reference_frame).speed
        b_name = "Луна (Муна)" if body.name == "Mun" else ("Кербин" if body.name == "Kerbin" else body.name)
        ut = sc.ut
        mass = v.mass
        thr = v.thrust
        row = [
            round(ut, 2), round(ut - t0, 2), round(v.met, 2), b_name, stage_name,
            round(fl.surface_altitude, 2), round(fl.mean_altitude, 2),
            round(spd_surf, 3), round(fl.vertical_speed, 3), round(fl.horizontal_speed, 3),
            round(orb.speed, 3), round(orb.apoapsis_altitude, 1), round(orb.periapsis_altitude, 1),
            round(orb.eccentricity, 5), round(math.degrees(orb.inclination), 3), round(orb.period, 1),
            round(safe(lambda: orb.time_to_apoapsis), 1), round(safe(lambda: orb.time_to_periapsis), 1),
            round(mass, 1), round(v.dry_mass, 1), round(thr, 1), round(v.max_thrust, 1),
            round(v.available_thrust, 1),
            round(v.specific_impulse, 2), round(v.vacuum_specific_impulse, 2),
            round(v.control.throttle, 3),
            round(thr / (mass * body.surface_gravity), 3) if mass > 0 else float('nan'),
            round(v.vacuum_specific_impulse * G0 * math.log(mass / v.dry_mass), 1)
                if v.dry_mass > 0 and v.vacuum_specific_impulse > 0 else 0,
            round(fl.g_force, 3), round(fl.dynamic_pressure, 2), round(fl.mach, 3),
            round(fl.atmosphere_density, 5), round(fl.static_pressure, 2),
            round(safe(lambda: math.sqrt(sum(c*c for c in fl.drag))), 1),
            round(safe(lambda: math.sqrt(sum(c*c for c in fl.lift))), 1),
            round(fl.angle_of_attack, 2), round(v.flight().pitch, 2), round(v.flight().heading, 2), round(v.flight().roll, 2),
            round(fl.latitude, 5), round(fl.longitude, 5),
            v.control.current_stage, len(v.parts.all),
            v.control.sas, v.control.rcs, sc.rails_warp_factor,
        ] + [round(v.resources.amount(r), 2) for r in RES]
        w_tel.writerow(row)

        if stats['mass_start'] is None: stats['mass_start'] = mass
        stats['mass_end'] = mass
        stats['min_mass'] = min(stats['min_mass'], mass)
        stats['max_mass'] = max(stats['max_mass'], mass)
        if spd_surf > stats['max_speed'] and body.name == 'Kerbin':
            stats['max_speed'], stats['max_speed_alt'] = spd_surf, fl.surface_altitude
        stats['max_g'] = max(stats['max_g'], fl.g_force) if fl.g_force == fl.g_force else stats['max_g']
        if fl.dynamic_pressure > stats['max_q']:
            stats['max_q'], stats['max_q_alt'] = fl.dynamic_pressure, fl.surface_altitude
        stats['max_mach'] = max(stats['max_mach'], fl.mach)
        f_tel.flush()
    except Exception:
        pass

def log_event(name, mass_before, parts_before):
    v = V()
    fl = v.flight()
    w_ev.writerow([round(sc.ut, 2), round(sc.ut - t0, 2), name, v.control.current_stage,
                   round(fl.surface_altitude, 1), round(v.flight(v.orbit.body.reference_frame).speed, 2),
                   round(mass_before, 1), round(v.mass, 1), parts_before, len(v.parts.all),
                   round(v.thrust, 1), round(v.resources.amount('LiquidFuel'), 1),
                   round(v.resources.amount('Oxidizer'), 1), round(v.resources.amount('SolidFuel'), 1)])
    f_ev.flush()

def do_stage(name):
    v = V()
    m, n = v.mass, len(v.parts.all)
    v.control.activate_next_stage()
    time.sleep(0.15)
    log_event(name, m, n)

def event_note(name):
    v = V()
    log_event(name, v.mass, len(v.parts.all))

def check_mun_stage():
    if surface_alt() < 15000:
        return
    v = V()
    if v.control.throttle > 0.1 and v.thrust == 0:
        lf = v.resources.amount('LiquidFuel')
        if lf > 1.0:
            print("переключение ступени торможения")
            do_stage("Переключение ступени торможения")
            time.sleep(1.0)

def landing_throttle(h, vv, mass, available, g):
    if not all(math.isfinite(x) for x in (h, vv, mass, available, g)):
        raise RuntimeError("Некорректные данные посадочного регулятора")
    if mass <= 0:
        raise RuntimeError("Некорректная масса")
    if available <= 0:
        return 1.0
    target = -min(25.0, max(0.5, math.sqrt(0.5 * max(h - 8.0, 0.0))))
    acceleration = max(0.0, g + (target - vv) / 2.0)
    if vv > 0.15:
        return 0.0
    return max(0.0, min(1.0, mass * acceleration / available))

def attitude_for_landing(h, vh_up, vh_north, vh_east):
    vh = math.hypot(vh_north, vh_east)
    if h < 3.0 or vh < 0.25:
        return 90.0, None, 0.0
    tilt = min(12.0, 2.5 * vh)
    if h < 60.0:
        tilt = min(tilt, 5.0)
    heading = (math.degrees(math.atan2(-vh_east, -vh_north)) + 360.0) % 360.0
    return 90.0 - tilt, heading, tilt


SITE_MAX_SLOPE = 5.0
SITE_SEARCH_HEIGHT = 2500.0
SITE_HOLD_HEIGHT = 650.0

def site_offset(body, lat, lon, north, east):
    radius = body.equatorial_radius
    return (lat + math.degrees(north / radius),
            (lon + math.degrees(east / (radius * max(0.05, math.cos(math.radians(lat))))) + 180) % 360 - 180)

def site_distance(body, lat, lon, target):
    north = math.radians(target[0] - lat) * body.equatorial_radius
    east = math.radians((target[1] - lon + 180) % 360 - 180) * body.equatorial_radius * math.cos(math.radians(lat))
    return north, east

def terrain_quality(body, lat, lon):
    z = body.surface_height(lat, lon)
    heights = []
    for n, e in [(15,0),(-15,0),(0,15),(0,-15),(10.6,10.6),(-10.6,-10.6),(10.6,-10.6),(-10.6,10.6)]:
        a, b = site_offset(body, lat, lon, n, e)
        heights.append(body.surface_height(a, b))
    slope = math.degrees(math.atan(max(abs(x-z) for x in heights) / 15.0))
    return slope, z

def search_site(v, body):
    fl = v.flight(body.reference_frame)
    lat, lon = fl.latitude, fl.longitude
    best = None
    for n in range(-800, 801, 200):
        for e in range(-800, 801, 200):
            f = v.flight(body.reference_frame)
            g = body.gravitational_parameter / (body.equatorial_radius + f.mean_altitude)**2
            if v.available_thrust <= v.mass*g*1.1:
                raise RuntimeError("Недостаточно тяги для безопасного поиска площадки")
            v.auto_pilot.target_pitch_and_heading(90, 90)
            v.control.throttle = max(0.0, min(1.0, v.mass*(g-f.vertical_speed/1.5)/v.available_thrust))
            a, b = site_offset(body, lat, lon, n, e)
            slope, z = terrain_quality(body, a, b)
            score = slope + math.hypot(n,e)/500.0
            if best is None or score < best[0]:
                best = (score, a, b, slope, z)
            log_data("Поиск ровной площадки")
    if best[3] > SITE_MAX_SLOPE:
        return None
    event_note("Выбрана площадка: широта %.5f, долгота %.5f, уклон %.2f град" % (best[1],best[2],best[3]))
    return best[1], best[2], best[4]

def dump_start_info():
    v = V()
    with open('luna9_parts_start.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['Деталь', 'Ступень (stage)', 'Ступень отделения (decouple_stage)', 'Масса (кг)',
                    'Сухая масса (кг)', 'Двигатель', 'Ресурсы (ед.)'])
        for p in v.parts.all:
            res = {}
            try:
                for r in p.resources.all:
                    res[r.name] = round(r.amount, 2)
            except Exception:
                pass
            w.writerow([p.title, p.stage, p.decouple_stage, round(p.mass, 2), round(p.dry_mass, 2),
                        'да' if p.engine is not None else '', str(res)])
    with open('luna9_engines_start.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['Двигатель', 'Ступень', 'Тяга макс. (Н)', 'Isp вакуум (с)', 'Isp у моря (с)',
                    'Мин. дроссель', 'Топливо'])
        for e in v.parts.engines:
            w.writerow([e.part.title, e.part.stage, round(e.max_thrust, 1),
                        round(e.vacuum_specific_impulse, 1), round(e.kerbin_sea_level_specific_impulse, 1),
                        e.min_throttle if hasattr(e, 'min_throttle') else '', ', '.join(e.propellant_names)])

try:
    landed_state = sc.VesselSituation.landed
    test_flight = V().flight(V().orbit.body.reference_frame)
    _ = test_flight.vertical_speed
    _ = V().situation
    print("предстартовая проверка пройдена")
    with open('luna9_error.txt', 'w', encoding='utf-8') as error_file:
        error_file.write('')
    dump_start_info()
    for _ in range(1):
        log_data("Предстарт")
        time.sleep(0.2)

    print("старт")
    set_warp(0)
    v = V()
    v.control.sas = False
    v.control.rcs = False
    v.control.throttle = 1.0
    start_alt = altitude()
    t0 = sc.ut
    do_stage("Старт (зажигание)")
    t_end = time.time() + 1.5
    while time.time() < t_end:
        log_data("Взлёт"); time.sleep(0.1)

    if V().thrust == 0 or (altitude() - start_alt) < 2.0:
        do_stage("Повторная активация ступени")
        time.sleep(1.0)

    V().auto_pilot.engaged = True
    V().auto_pilot.target_pitch_and_heading(90, 90)
    fairing_dropped = False
    TARGET_ORBIT = 82000

    while apoapsis() < TARGET_ORBIT:
        alt = altitude()
        if alt > 3000:
            V().auto_pilot.target_pitch_and_heading(90 * (1 - min(1.0, (alt - 3000) / 50000)), 90)
        if alt > 55000 and not fairing_dropped:
            print("сброс обтекателя")
            m, n = V().mass, len(V().parts.all)
            for f in V().parts.fairings:
                f.jettison()
            fairing_dropped = True
            time.sleep(0.2)
            log_event("Сброс обтекателя", m, n)
        if alt > 500 and (stage_out_of_fuel() or (V().thrust == 0 and V().control.throttle > 0)):
            print("отделение ступени")
            do_stage("Отделение ступени (выведение)")
            time.sleep(1.2)
            if V().thrust == 0:
                do_stage("Доп. активация ступени (выведение)")
                time.sleep(0.5)
        log_data("Выведение")
        time.sleep(0.2)

    stats['ascent_end_ut'] = sc.ut
    V().control.throttle = 0.0
    V().auto_pilot.target_pitch_and_heading(0, 90)
    event_note("Отсечка тяги: апоцентр %d м достигнут" % TARGET_ORBIT)
    print("выход на опорную орбиту")
    while V().orbit.time_to_apoapsis > 32:
        tta = V().orbit.time_to_apoapsis
        set_warp(0 if altitude() <= 70200 or tta <= 38 else (4 if tta > 120 else 3))
        log_data("Полёт к апоцентру")
        time.sleep(0.1)

    set_warp(0)
    V().control.throttle = 1.0
    event_note("Старт манёвра округления орбиты")
    while periapsis() < TARGET_ORBIT - 5000:
        V().auto_pilot.target_pitch_and_heading(10 if V().orbit.time_to_apoapsis > 100 else 4, 90)
        if stage_out_of_fuel() or (V().thrust == 0 and V().control.throttle > 0):
            do_stage("Отделение ступени (округление)")
            time.sleep(0.8)
            if V().thrust == 0:
                do_stage("Доп. активация ступени (округление)")
                time.sleep(0.5)
        log_data("Округление орбиты")
        time.sleep(0.1)

    V().control.throttle = 0.0
    stats['orbit_ut'] = sc.ut
    print("опорная орбита достигнута сброс третьей ступени")
    event_note("Опорная орбита достигнута")
    stats['mass_orbit'] = snapshot_mass()
    do_stage("Сброс 3-й ступени")
    time.sleep(0.8)
    log_data("Опорная орбита")

    print("ожидание окна перелёта к луне")
    V().auto_pilot.reference_frame = V().orbital_reference_frame
    V().auto_pilot.target_direction = (0, 1, 0)

    while True:
        vx, vy, vz = V().position(kerbin.non_rotating_reference_frame)
        mx, my, mz = mun.position(kerbin.non_rotating_reference_frame)
        phase = math.degrees(math.atan2(mz, mx) - math.atan2(vz, vx)) % 360
        diff = (phase - 103.0) % 360
        if 101.5 <= phase <= 104.5:
            set_warp(0)
            break
        set_warp(0 if diff < 10.0 else (2 if diff < 25.0 else (3 if diff < 60.0 else (4 if diff < 200.0 else 5))))
        log_data("Ожидание окна")
        time.sleep(0.1)

    set_warp(0)
    time.sleep(1.0)
    print("разгон к луне")
    event_note("Начало разгона к Луне (фазовый угол %.1f град)" % phase)
    V().control.throttle = 1.0
    while apoapsis() < 11000000:
        log_data("Разгон к Луне")
        time.sleep(0.1)

    V().control.throttle = 0.25
    while True:
        no = V().orbit.next_orbit
        if (no is not None and no.body == mun and no.periapsis_altitude < -150000) or apoapsis() > 14000000:
            break
        log_data("Наведение в центр Луны")
        time.sleep(0.05)

    V().control.throttle = 0.0
    event_note("Конец разгона: апоцентр %.0f м" % apoapsis())
    print("траектория проходит через центр луны ускоряю перелёт")

    while orbit_body() != mun:
        t_soi = V().orbit.time_to_soi_change
        set_warp(7 if t_soi > 600 else (5 if t_soi > 120 else (3 if t_soi > 25 else 0)))
        log_data("Перелёт к Луне")
        time.sleep(0.1)

    set_warp(0)
    stats['soi_ut'] = sc.ut
    stats['mass_mun_entry'] = snapshot_mass()
    event_note("Вход в сферу влияния Луны")
    print("вход в гравитацию луны ориентация на торможение")
    V().auto_pilot.reference_frame = V().surface_velocity_reference_frame
    V().auto_pilot.target_direction = (0, -1, 0)
    t_end = time.time() + 4.0
    while time.time() < t_end:
        log_data("Ориентация у Луны"); time.sleep(0.1)

    if periapsis() > -50000:
        print("коррекция попадания в поверхность луны")
        event_note("Коррекция попадания в поверхность")
        V().control.throttle = 0.6
        while periapsis() > -50000:
            check_mun_stage()
            log_data("Коррекция падения")
            time.sleep(0.1)
        V().control.throttle = 0.0

    while surface_alt() > 500000:
        coast_warp(500000)
        log_data("Снижение (>500 км)")
        time.sleep(0.1)

    set_warp(0)
    print("высота 500 000 метров небольшое торможение")
    event_note("Торможение на 500 км (5 с, дроссель 0.5)")
    V().control.throttle = 0.5
    t_end = time.time() + 5.0
    while time.time() < t_end:
        check_mun_stage()
        log_data("Торможение 500 км")
        time.sleep(0.1)
    V().control.throttle = 0.0

    while surface_alt() > 100000:
        coast_warp(100000)
        log_data("Снижение (100-500 км)")
        time.sleep(0.1)
    set_warp(0)

    print("высота 100 000 метров торможение до 60 метров в секунду")
    event_note("Торможение на 100 км: цель 60 м/с")
    V().control.throttle = 1.0
    while mun_speed() > 60.0:
        check_mun_stage()
        log_data("Торможение 100 км")
        time.sleep(0.05)
    V().control.throttle = 0.0
    event_note("Конец торможения 100 км")

    while surface_alt() > 25000:
        coast_warp(25000)
        log_data("Снижение (25-100 км)")
        time.sleep(0.1)
    set_warp(0)

    print("высота 25 000 метров торможение до 30 метров в секунду и включение rcs")
    event_note("Торможение на 25 км: цель 30 м/с, RCS вкл.")
    V().control.rcs = True
    V().control.throttle = 1.0
    while mun_speed() > 30.0:
        check_mun_stage()
        log_data("Торможение 25 км")
        time.sleep(0.05)
    V().control.throttle = 0.0
    event_note("Конец торможения 25 км")

    while surface_alt() > 12000:
        coast_warp(12000)
        log_data("Снижение (12-25 км)")
        time.sleep(0.05)
    set_warp(0)

    print("высота 12 000 метров плавный контролируемый спуск")
    event_note("Начало плавного спуска (12 км)")
    print("посадка rcs включён гашение горизонтальной скорости")
    set_warp(0)
    set_phys(0)
    v = V()
    v.control.rcs = True
    v.control.sas = False
    v.auto_pilot.reference_frame = v.surface_reference_frame
    v.auto_pilot.target_pitch_and_heading(90, 90)
    v.auto_pilot.engaged = True
    last_heading = 90.0
    contact_since = None
    last_report = 0.0
    landing_start = time.monotonic()
    landing_site = None
    site_arrived = False
    last_airborne = None
    touchdown_recorded = False
    scan_retry = 0.0
    while True:
        v = V()
        body = v.orbit.body
        fl = v.flight(body.reference_frame)
        h = fl.surface_altitude
        vv = fl.vertical_speed
        speed = fl.speed
        log_data("Посадка")
        if len(v.parts.all) == 0 or v.mass <= 0:
            raise RuntimeError("Аппарат разрушен; успешной посадки нет.")
        if v.situation == landed_state:
            v.control.throttle = 0.0
            v.control.rcs = False
            v.auto_pilot.engaged = False
            v.control.sas = False
            if speed < 0.15 and v.flight().pitch > 80.0:
                if contact_since is None:
                    contact_since = time.monotonic()
                if time.monotonic() - contact_since >= 8.0:
                    if last_airborne is not None:
                        stats['touchdown_speed'] = last_airborne[1]
                        stats['touchdown_ut'] = last_airborne[0]
                    stats['land_ut'] = sc.ut
                    event_note("Посадка: landed, скорость <0.15 м/с, тангаж >80 град в течение 8 с")
                    log_data("Посадка завершена, сборка без отделения")
                    print("посадка подтверждена")
                    break
            else:
                contact_since = None
            time.sleep(0.1)
            continue
        if contact_since is not None:
            contact_since = None
            v.control.rcs = True
            v.auto_pilot.engaged = True
        g = body.gravitational_parameter / (body.equatorial_radius + fl.mean_altitude)**2
        vel = sc.transform_direction(fl.velocity, body.reference_frame, v.surface_reference_frame)
        pitch_cmd, heading_cmd, tilt = attitude_for_landing(h, vel[0], vel[1], vel[2])
        if heading_cmd is None:
            heading_cmd = last_heading
        last_heading = heading_cmd
        v.auto_pilot.target_pitch_and_heading(pitch_cmd, heading_cmd)
        last_airborne = (sc.ut, speed, vv, fl.horizontal_speed)
        if landing_site is None and h < SITE_SEARCH_HEIGHT and time.monotonic() >= scan_retry:
            if abs(vv) > 1.0:
                v.control.throttle = max(0.0, min(1.0, v.mass*(g-vv/1.5)/max(v.available_thrust, 1.0)))
                time.sleep(0.05)
                continue
            landing_site = search_site(v, body)
            scan_retry = time.monotonic() + 15.0
            if landing_site is None:
                print("нет площадки с уклоном не более 5 градусов в зоне поиска удерживаю высоту нужен другой район")
            continue
        if landing_site is None and h < SITE_SEARCH_HEIGHT:
            v.control.throttle = max(0.0, min(1.0, v.mass*(g-vv/1.5)/max(v.available_thrust, 1.0)))
            time.sleep(0.05)
            continue
        if landing_site is not None and not site_arrived:
            dn, de = site_distance(body, fl.latitude, fl.longitude, landing_site)
            distance = math.hypot(dn, de)
            desired_n = max(-10.0, min(10.0, dn*0.06))
            desired_e = max(-10.0, min(10.0, de*0.06))
            an = max(-0.3, min(0.3, (desired_n-vel[1])/3.0))
            ae = max(-0.3, min(0.3, (desired_e-vel[2])/3.0))
            tilt = min(15.0, math.degrees(math.atan2(math.hypot(an,ae), g)))
            heading_cmd = math.degrees(math.atan2(ae, an)) % 360
            v.auto_pilot.target_pitch_and_heading(90.0-tilt, heading_cmd)
            target_vv = max(-5.0, min(5.0, (SITE_HOLD_HEIGHT-h)*0.04))
            command = max(0.0, min(1.0, v.mass*max(0.0,g+(target_vv-vv)/2.0)/max(v.available_thrust,1.0)))
            if distance < 10.0 and fl.horizontal_speed < 0.2 and h < 800:
                site_arrived = True
                event_note("Перелёт к площадке завершён")
        else:
            command = landing_throttle(h, vv, v.mass, v.available_thrust, g)
        command = min(1.0, command / max(0.85, math.cos(math.radians(tilt))))
        v.control.throttle = command
        now = time.monotonic()
        if now - last_report >= 2.0:
            print(f"высота {h:.1f} вертикальная скорость {vv:.2f} газ {command:.3f} горизонтальная скорость {math.hypot(vel[1], vel[2]):.2f} наклон {tilt:.1f} rcs {v.control.rcs}")
            last_report = now
        if now - landing_start > 2400:
            raise RuntimeError("Посадка не завершилась за 40 минут реального времени.")
        time.sleep(0.05)

except Exception:
    error_text = traceback.format_exc()
    with open('luna9_error.txt', 'w', encoding='utf-8') as error_file:
        error_file.write(error_text)
    print(error_text)
    print("ошибка текст сохранён в файле ошибок тяга будет выключена")
    raise
finally:
    try:
        V().control.throttle = 0.0
        set_phys(0)
    except Exception:
        pass
    set_warp(0)
    try:
        def fmt(x): return 'нет данных' if x is None else x
        with open('luna9_summary.txt', 'w', encoding='utf-8') as f:
            f.write("ИТОГОВАЯ СВОДКА ПОЛЁТА «ЛУНА-9» (KSP)\n")
            f.write("Масса на старте, кг: %s\n" % fmt(stats['mass_start']))
            f.write("Масса на опорной орбите (до сброса 3-й ступени), кг: %s\n" % fmt(stats['mass_orbit']))
            f.write("Масса при входе в сферу влияния Луны, кг: %s\n" % fmt(stats['mass_mun_entry']))
            f.write("Масса в конце полёта, кг: %s\n" % fmt(stats['mass_end']))
            f.write("Макс. скорость у Кербина, м/с: %.1f на высоте %.0f м\n" % (stats['max_speed'], stats['max_speed_alt']))
            f.write("Макс. перегрузка, g: %.2f\n" % stats['max_g'])
            f.write("Макс. скоростной напор q, Па: %.0f на высоте %.0f м\n" % (stats['max_q'], stats['max_q_alt']))
            f.write("Макс. число Маха: %.2f\n" % stats['max_mach'])
            f.write("Скорость в последней воздушной записи перед устойчивой посадкой, м/с: %s\n" % fmt(stats['touchdown_speed']))
            if stats['ascent_end_ut']: f.write("Длительность выведения (T+), с: %.1f\n" % (stats['ascent_end_ut'] - t0))
            if stats['orbit_ut']:      f.write("Время выхода на орбиту (T+), с: %.1f\n" % (stats['orbit_ut'] - t0))
            if stats['soi_ut']:        f.write("Вход в сферу влияния Луны (T+), с: %.1f\n" % (stats['soi_ut'] - t0))
            if stats['land_ut']:       f.write("Посадка (T+), с: %.1f\n" % (stats['land_ut'] - t0))
            if stats['mass_start'] and stats['mass_end']:
                f.write("Израсходовано / сброшено массы, кг: %.0f\n" % (stats['mass_start'] - stats['mass_end']))
            f.write("\nΔv по формуле Циолковскому считайте по luna9_events.csv и luna9_telemetry_full.csv:\n")
            f.write("  Δv = Isp*g0*ln(m_до/m_после) для каждого участка работы двигателя.\n")
    except Exception:
        pass
    f_tel.close()
    f_ev.close()
