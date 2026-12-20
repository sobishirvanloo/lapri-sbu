"""Server-side physics, trajectory, and anti-cheat verification for Opto-Mouse Maze Pro."""
import copy
import math

from content.opto_solutions import COLS, ROWS, _load_opto_levels, simulate_level_beams

ROTATABLE_KINDS = frozenset({'mirror', 'splitter', 'dichroic', 'prism', 'polarizer'})


def apply_variant_to_level(lvl_template, variant):
    """Return a deep-copied level dict with the run's random variant applied."""
    lvl = copy.deepcopy(lvl_template)
    if not variant:
        return lvl
    lid = lvl['id']
    if lid in (5, 6, 7) and lvl.get('lasers') and lvl.get('detectors'):
        lvl['lasers'][0]['power'] = variant['power']
        lvl['detectors'][0]['targetPower'] = variant['target']
        lvl['detectors'][0]['tolPower'] = variant['tol']
    elif lid == 8 and lvl.get('lasers') and len(lvl.get('detectors') or []) >= 2:
        lvl['lasers'][0]['power'] = variant['power']
        lvl['lasers'][0]['pol'] = variant['pol']
        lvl['detectors'][0]['targetPower'] = variant['d1_target']
        lvl['detectors'][0]['tolPower'] = variant['d1_tol']
        lvl['detectors'][1]['targetPower'] = variant['d2_target']
        lvl['detectors'][1]['tolPower'] = variant['d2_tol']
    elif lid == 9 and lvl.get('lasers') and lvl.get('detectors'):
        lvl['lasers'][0]['power'] = variant['p_red']
        lvl['lasers'][0]['power2'] = variant['p_green']
        lvl['detectors'][0]['targetPower'] = variant['target']
        lvl['detectors'][0]['tolPower'] = variant['tol']
    elif lid == 10 and lvl.get('lasers') and len(lvl.get('detectors') or []) >= 2:
        lvl['lasers'][0]['power'] = variant['p_red']
        lvl['lasers'][0]['pol'] = variant['pol']
        lvl['lasers'][0]['power2'] = variant['p_green']
        lvl['detectors'][0]['targetPower'] = variant['d_green_target']
        lvl['detectors'][0]['tolPower'] = variant['d_green_tol']
        lvl['detectors'][1]['targetPower'] = variant['d_red_target']
        lvl['detectors'][1]['tolPower'] = variant['d_red_tol']
    return lvl


def _find_char(lvl_map, target):
    for y in range(ROWS):
        for x in range(COLS):
            if lvl_map[y][x] == target:
                return x + 0.5, y + 0.5
    return 1.5, 1.5


def _is_wall_pt(lvl_map, x, y):
    cx, cy = math.floor(x), math.floor(y)
    if cx < 0 or cx >= COLS or cy < 0 or cy >= ROWS:
        return True
    return lvl_map[cy][cx] == '#'


def _dist_pt_seg(px, py, x1, y1, x2, y2):
    vx, vy = x2 - x1, y2 - y1
    wx, wy = px - x1, py - y1
    c1 = wx * vx + wy * vy
    if c1 <= 0:
        return math.hypot(px - x1, py - y1)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - x2, py - y2)
    b = c1 / c2
    return math.hypot(px - (x1 + b * vx), py - (y1 + b * vy))


def _validate_placed_list(lvl, placed):
    """Validate cell bounds, wall clearance, no stacking, angles, and inventory limits."""
    inv = lvl.get('inventory') or {}
    lvl_map = lvl['map']
    counts = {}
    seen_cells = set()
    for opt in placed:
        cx, cy, kind, angle = opt['cx'], opt['cy'], opt['kind'], opt['angle']
        if not (0 <= cx < COLS and 0 <= cy < ROWS) or lvl_map[cy][cx] == '#':
            return False, 'invalid_optic_cell'
        if (cx, cy) in seen_cells:
            return False, 'duplicate_optic_cell'
        seen_cells.add((cx, cy))
        counts[kind] = counts.get(kind, 0) + 1
        if counts[kind] > int(inv.get(kind, 0)):
            return False, 'inventory_exceeded'
        if kind in ROTATABLE_KINDS and (angle % 15) != 0:
            return False, 'invalid_optic_angle'
    return True, ''


def verify_opto_submission(
    level,
    variant,
    replay_clean,
    *,
    time_ms,
    laser_hits,
    detector_burns,
    client_sniper,
):
    """Verify full run physics, trajectory, optics, and compute server badges/counts."""
    levels = {l['id']: l for l in _load_opto_levels()}
    if level not in levels:
        return False, 'invalid_level', {}
    lvl = apply_variant_to_level(levels[level], variant)
    lvl_map = lvl['map']

    frames = replay_clean.get('frames') if isinstance(replay_clean, dict) else None
    optics_timeline = replay_clean.get('optics') if isinstance(replay_clean, dict) else None
    if not isinstance(frames, list) or len(frames) < 2:
        return False, 'missing_replay_data', {}

    final_placed = []
    if isinstance(optics_timeline, list) and optics_timeline:
        for ev in optics_timeline:
            ok_snap, err_snap = _validate_placed_list(lvl, ev.get('placed') or [])
            if not ok_snap:
                return False, err_snap, {}
        final_placed = list(optics_timeline[-1].get('placed') or [])

    # 1. Optical Solution Verification (Stages 5..10 + any detector stage)
    all_good, any_bad, _, final_segs = simulate_level_beams(lvl, final_placed, include_pulsing=False)
    if lvl.get('detectors') and (not all_good or any_bad):
        return False, 'invalid_optical_solution', {}

    # Check if intermediate optic states held overloading/wrong rays for >= 0.50s (sniper check)
    sniper_server_ok = bool(level >= 5 and detector_burns == 0 and client_sniper)
    if sniper_server_ok and isinstance(optics_timeline, list) and lvl.get('detectors'):
        for idx_ev, ev in enumerate(optics_timeline):
            next_t = optics_timeline[idx_ev + 1]['t'] if idx_ev + 1 < len(optics_timeline) else (time_ms / 1000.0)
            _, ev_bad, _, _ = simulate_level_beams(lvl, ev.get('placed') or [], include_pulsing=False)
            if ev_bad and (next_t - ev['t']) >= 0.18:
                sniper_server_ok = False
                break

    # 2. Trajectory Anti-Teleport & Anti-Wall-Hack Verification
    sx, sy = _find_char(lvl_map, 'S')
    ex, ey = _find_char(lvl_map, 'E')
    if math.hypot(frames[0]['x'] - sx, frames[0]['y'] - sy) > 1.4:
        return False, 'invalid_trajectory_start', {}
    if math.hypot(frames[-1]['x'] - ex, frames[-1]['y'] - ey) > 1.05:
        return False, 'invalid_trajectory_end', {}
    if time_ms > 4500 and (frames[-1]['t'] * 1000.0) < (time_ms - 4500):
        return False, 'incomplete_trajectory', {}

    resets_seen = 0
    last_run_start = 0
    prev_t = -0.01
    for idx, fr in enumerate(frames):
        t_cur, x_cur, y_cur = fr['t'], fr['x'], fr['y']
        if t_cur < prev_t - 0.05:
            return False, 'non_monotonic_trajectory', {}
        if _is_wall_pt(lvl_map, x_cur, y_cur):
            return False, 'wall_collision_cheat', {}
        if idx > 0:
            pf = frames[idx - 1]
            dx = x_cur - pf['x']
            dy = y_cur - pf['y']
            dist = math.hypot(dx, dy)
            is_reset_jump = dist > 1.85 and math.hypot(x_cur - sx, y_cur - sy) <= 0.85
            if is_reset_jump:
                resets_seen += 1
                last_run_start = idx
                if resets_seen > (laser_hits + detector_burns):
                    return False, 'teleport_detected', {}
            else:
                dt_step = max(0.05, t_cur - pf['t'])
                if dist > max(2.2, 6.8 * min(0.65, dt_step) + 0.8):
                    return False, 'teleport_detected', {}
                # Dense wall-tunnel check along step segment (allow orthogonal L-corner rounding for short steps)
                steps = max(2, int(math.ceil(dist / 0.25)))
                blocked_mid = any(
                    _is_wall_pt(lvl_map, pf['x'] + dx * (k / steps), pf['y'] + dy * (k / steps))
                    for k in range(1, steps)
                )
                if blocked_mid:
                    corner_clear = (
                        dist <= 1.50
                        and (not _is_wall_pt(lvl_map, x_cur, pf['y']) or not _is_wall_pt(lvl_map, pf['x'], y_cur))
                    )
                    if not corner_clear:
                        return False, 'wall_collision_cheat', {}
        prev_t = t_cur

    final_life = frames[last_run_start:]
    path_dist = sum(
        math.hypot(final_life[i]['x'] - final_life[i - 1]['x'], final_life[i]['y'] - final_life[i - 1]['y'])
        for i in range(1, len(final_life))
    )
    if path_dist < 11.0:
        return False, 'invalid_trajectory_length', {}

    # Stage 3 gate unlock windows: pressure plate must be visited before passing gate g3 to E
    plates = lvl.get('plates') or []
    gate_windows = {}
    for pl in plates:
        visit_times = [
            fr['t']
            for fr in final_life[:-1]
            if math.hypot(fr['x'] - pl['x'], fr['y'] - pl['y']) <= 0.9
        ]
        if not visit_times:
            return False, 'gate_not_unlocked', {}
        dur = float(pl.get('duration', 6.5)) + 0.35
        gate_id = pl.get('targetGate')
        if gate_id:
            gate_windows.setdefault(gate_id, []).extend((vt, vt + dur) for vt in visit_times)

    # Verify static/dual beams cannot be crossed after final optics settle (unless gate unlocked by plate)
    settled_t = optics_timeline[-1]['t'] if isinstance(optics_timeline, list) and optics_timeline else 0.0
    for fr in final_life:
        if fr['t'] >= settled_t + 0.35:
            for seg in final_segs:
                gate_id = seg.get('gate_id')
                if gate_id and any(w0 <= fr['t'] <= w1 for w0, w1 in gate_windows.get(gate_id, ())):
                    continue
                if _dist_pt_seg(fr['x'], fr['y'], seg['gx1'], seg['gy1'], seg['gx2'], seg['gy2']) < 0.14:
                    return False, 'laser_beam_violation', {}

    # Authoritative server-derived badges & element count
    rz = lvl.get('riskZone')
    took_risk_server = False
    if isinstance(rz, dict):
        took_risk_server = any(
            rz['x1'] <= math.floor(fr['x']) <= rz['x2'] and rz['y1'] <= math.floor(fr['y']) <= rz['y2']
            for fr in final_life
        )

    return True, '', {
        'elements_used': len(final_placed),
        'took_risk_path': took_risk_server,
        'first_shot_sniper': sniper_server_ok,
    }
