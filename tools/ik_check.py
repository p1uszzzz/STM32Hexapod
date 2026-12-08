#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ik_check.py — 腿长 / 工作空间 / 舵机角度自查工具（不需要第三方库）

算法与固件完全一致，可直接对照：
    Core/Src/leg_ik.c   inverseKinematics()      竖直面两自由度几何解算
    Core/Src/gait.c     hip_angle/femur_angle/tibia_angle()   IK 角 → 舵机 0~180

模型（现场实测口径）：
    所有舵机 90° 时整条腿竖直向上（中性姿态轴），股连杆 57.9 与胫连杆 110
    构成竖直面内的两自由度平面臂；股关节角1、膝关节角2 均限 ±90°。

坐标原点（很容易搞错）：
    inverseKinematics 的 (x, y, z) 以「该腿的股关节转轴中心」为原点，
    平面两连杆就是从股关节转轴出发的，所以公式里没有 LEG_L1。
    LEG_L1 = 22.3 mm 是「髋舵机竖直轴 → 股关节转轴」的水平偏移，只决定腿
    装在身体的哪个位置。若你按髋舵机轴量了坐标，加 --from-hip 让本工具先
    把径向减掉 L1 再算；也可以用 --point 逐个点核对。

用法：
    python tools/ik_check.py                          # 固件当前的腿长与 home 表
    python tools/ik_check.py --stride 30 --lift 10     # 顺带算步态包络
    python tools/ik_check.py --point 0 117.2 -75.2     # 算单个目标点（第 2 条腿）
    python tools/ik_check.py --point 75.3 89.7 -75.2 --leg 1 --from-hip
    python tools/ik_check.py --l2 57.9 --l3 110 --hip-min 15 --hip-max 165

输出：
    1. 工作空间范围（hypot(L2,L3) ~ L2+L3）
    2. home 姿态每腿的 IK 角 → 舵机角，标出哪一路被软限位截断
    3. 可选：单个目标点、步态扫掠包络
"""

import argparse
import math

# ---------------------------------------------------------------- 固件常量
# 腿序 1~6 = 前左 / 中左 / 后左 / 前右 / 中右 / 后右
LEG_NAMES = ["1 前左", "2 中左", "3 后左", "4 前右", "5 中右", "6 后右"]

CH_HIP = [0, 3, 6, 9, 12, 15]
CH_FEMUR = [1, 4, 7, 10, 13, 16]
CH_TIBIA = [2, 5, 8, 11, 14, 17]

GROUP = [1, 0, 1, 0, 1, 0]              # 三角步态 A/B 组

# 角度层（gait.c）：servo = 90 + DIR * (IK角 - 中位角) + trim，再夹软限位
DIR_HIP = [1, 1, 1, -1, -1, -1]         # 实测：髋 servo 增大 = 腿朝后扫（左右镜像）
DIR_FEMUR = [-1, -1, -1, -1, -1, -1]    # 实测装法：股关节方向与几何角相反
DIR_TIBIA = [1, 1, 1, 1, 1, 1]

HIP_MID = [90.0, 90.0, 90.0, -90.0, -90.0, -90.0]   # servo 90° 时的 hip_ik
SERVO_MID = 90.0
FEMUR_MID = 0.0                          # servo 90° 时 角1 = 0（中性姿态轴）
TIBIA_MID = 0.0                          # servo 90° 时 角2 = 0（与股连杆共线）

NEUTRAL_UP = 1                           # 与 leg_ik.h 的 LEG_IK_NEUTRAL_UP 对应
JOINT_MAX_DEG = 90.0                     # 两关节机械行程 ±90°
LEG_L1 = 22.3                            # 髋轴 → 股关节转轴的水平偏移（不参与解算）

# LEG_HOME（x 前 / y 左 / z 上，足在下方为负；原点 = 该腿股关节转轴）
HOME = [
    (75.3, 89.7, -75.2),
    (0.0, 117.2, -75.2),
    (-75.3, 89.7, -75.2),
    (75.3, -89.7, -75.2),
    (0.0, -117.2, -75.2),
    (-75.3, -89.7, -75.2),
]

DMAX_SCALE = 0.999    # 与 leg_ik.c 的 IK_DMAX_SCALE 对应
DMIN_SCALE = 1.001    # 与 leg_ik.c 的 IK_DMIN_SCALE 对应
D_EPS = 1.0
RAD2DEG = 57.29578


def reach_limits(l2, l3):
    """工作空间：|角2| <= 90° ⇒ cos角2 >= 0 ⇒ d >= hypot(l2, l3)"""
    return math.hypot(l2, l3), l2 + l3


def from_hip_frame(x, y, z, l1):
    """把“以髋舵机竖直轴为原点”的坐标换成“以股关节转轴为原点”。

    只改径向长度：r' = r - l1，方向不变（z 不变）。
    r < l1 时（点落在转轴内侧）原样返回，交给下面的越界保护处理。
    """
    r = math.hypot(x, y)
    if r <= 1e-6:
        return x, y, z
    r2 = r - l1
    if r2 <= 0.0:
        r2 = 1e-6
    k = r2 / r
    return x * k, y * k, z


def ik(l2, l3, x, y, z):
    """返回 (hip_deg, femur_deg, tibia_deg, d, projected, limited)。"""
    hip = math.degrees(math.atan2(y, x))

    radial = math.hypot(x, y)
    axis = z if NEUTRAL_UP else -z

    d = math.hypot(radial, axis)
    if d < D_EPS:
        radial, axis, d = 0.0, -1.0, 1.0

    r_min, r_max = reach_limits(l2, l3)
    d_max, d_min = r_max * DMAX_SCALE, r_min * DMIN_SCALE
    projected = False
    if d > d_max or d < d_min:
        target = d_max if d > d_max else d_min
        scale = target / d
        radial *= scale
        axis *= scale
        d = target
        projected = True

    cos_t = (d * d - l2 * l2 - l3 * l3) / (2.0 * l2 * l3)
    cos_t = max(-1.0, min(1.0, cos_t))
    tibia = math.degrees(math.acos(cos_t))          # 角2，0~90°

    phi = math.degrees(math.atan2(radial, axis))
    beta = math.degrees(math.atan2(l3 * math.sin(math.radians(tibia)),
                                   l2 + l3 * math.cos(math.radians(tibia))))
    femur = phi - beta                              # 角1

    limited = False
    if abs(femur) > JOINT_MAX_DEG:
        femur = math.copysign(JOINT_MAX_DEG, femur)
        limited = True
    if abs(tibia) > JOINT_MAX_DEG:
        tibia = math.copysign(JOINT_MAX_DEG, tibia)
        limited = True

    return hip, femur, tibia, d, projected, limited


def map_joint(ik_deg, mid_deg, direction):
    """gait.c joint_angle() 的映射：servo = 90 + DIR*(IK - 中位)"""
    return SERVO_MID + direction * (ik_deg - mid_deg)


def servo_of(leg, hip_deg, femur_deg, tibia_deg, hip_lim, leg_lim):
    """返回 (舵机角三元组, 是否被限幅)"""
    raw = [
        map_joint(hip_deg, HIP_MID[leg], DIR_HIP[leg]),
        map_joint(femur_deg, FEMUR_MID, DIR_FEMUR[leg]),
        map_joint(tibia_deg, TIBIA_MID, DIR_TIBIA[leg]),
    ]
    lims = [hip_lim, leg_lim, leg_lim]
    out = [min(lims[i][1], max(lims[i][0], v)) for i, v in enumerate(raw)]
    cut = [abs(a - b) > 1e-9 for a, b in zip(raw, out)]
    return out, cut


def calc(l2, l3, leg, p, hip_lim, leg_lim, from_hip):
    """单个目标点的完整链路：坐标换原点 → IK → 舵机角。"""
    x, y, z = p
    if from_hip:
        x, y, z = from_hip_frame(x, y, z, LEG_L1)
    hip, fem, tib, d, projected, limited = ik(l2, l3, x, y, z)
    sv, cut = servo_of(leg, hip, fem, tib, hip_lim, leg_lim)
    return x, y, z, hip, fem, tib, d, projected, limited, sv, cut


def main():
    ap = argparse.ArgumentParser(description="腿长 / 工作空间 / 舵机角度自查")
    ap.add_argument("--l2", type=float, default=57.9, help="股连杆长度 mm")
    ap.add_argument("--l3", type=float, default=110.0, help="胫连杆长度 mm")
    ap.add_argument("--l1", type=float, default=LEG_L1,
                    help="髋轴→股关节转轴的水平偏移 mm（只用于 --from-hip）")
    ap.add_argument("--stride", type=float, default=30.0,
                    help="步态扫掠用的步幅 mm（<=0 跳过扫掠）")
    ap.add_argument("--lift", type=float, default=10.0, help="抬腿高度 mm")
    ap.add_argument("--hip-min", type=float, default=15.0, help="髋软限位下限（度）")
    ap.add_argument("--hip-max", type=float, default=165.0, help="髋软限位上限（度）")
    ap.add_argument("--leg-min", type=float, default=5.0, help="股/膝软限位下限（度）")
    ap.add_argument("--leg-max", type=float, default=175.0, help="股/膝软限位上限（度）")
    ap.add_argument("--point", type=float, nargs=3, metavar=("X", "Y", "Z"),
                    help="只算一个目标点（mm），与 --leg 配合")
    ap.add_argument("--leg", type=int, default=2, help="--point 用的腿号 1~6，默认 2")
    ap.add_argument("--from-hip", action="store_true",
                    help="输入的坐标原点在髋舵机竖直轴（先径向减 L1 再算）")
    args = ap.parse_args()

    l1 = args.l1
    l2, l3 = args.l2, args.l3
    hip_lim = (args.hip_min, args.hip_max)
    leg_lim = (args.leg_min, args.leg_max)
    r_min, r_max = reach_limits(l2, l3)

    print("=" * 78)
    print("腿长：股连杆 L2 = %.2f  胫连杆 L3 = %.2f mm" % (l2, l3))
    print("L1 偏移（髋轴 → 股关节转轴）= %.1f mm，不参与平面解算" % l1)
    print("中性姿态：舵机 90°/90° → 整条腿竖直%s" % ("向上" if NEUTRAL_UP else "向下"))
    print("工作空间（股关节转轴 → 足端 的 d）：%.2f ~ %.2f mm（因 角2 限 ±90°）"
          % (r_min, r_max))
    print("软限位：髋 %.1f~%.1f   股/膝 %.1f~%.1f 度"
          % (hip_lim[0], hip_lim[1], leg_lim[0], leg_lim[1]))
    print("坐标原点：%s" % ("髋舵机轴（已按 L1 换算到股关节转轴）"
                            if args.from_hip else "该腿股关节转轴中心"))
    print("=" * 78)

    bad = 0

    # ------------------------------------------------ 单个目标点
    if args.point is not None:
        leg = args.leg
        if leg < 1 or leg > 6:
            print("[错误] --leg 只能是 1~6")
            return 2
        x0, y0, z0 = args.point
        x, y, z, hip, fem, tib, d, projected, limited, sv, cut = calc(
            l2, l3, leg - 1, args.point, hip_lim, leg_lim, args.from_hip)
        print("\n[0] 单点核对（%s）" % LEG_NAMES[leg - 1])
        print("-" * 78)
        print("  输入坐标          : (%.2f, %.2f, %.2f) mm" % (x0, y0, z0))
        if args.from_hip:
            print("  换算到股关节原点  : (%.2f, %.2f, %.2f) mm（径向 -%.1f）"
                  % (x, y, z, l1))
        print("  d                 : %.2f mm" % d)
        print("  hip / 角1 / 角2   : %.2f° / %.2f° / %.2f°" % (hip, fem, tib))
        print("  舵机 髋/股/膝     : %.1f / %.1f / %.1f" % (sv[0], sv[1], sv[2]))
        notes = []
        if projected:
            notes.append("d 越界，已沿视线投影到边界")
        if limited:
            notes.append("IK 角撞 ±90° 被夹")
        if any(cut):
            notes.append("舵机撞软限位被夹")
        print("  备注              : %s" % ("；".join(notes) if notes else "正常，无截断"))
        print("-" * 78)
        if notes:
            bad += 1
        print("\n结论：%s" % ("全部通过 [PASS]" if bad == 0 else "存在 %d 处问题 [FAIL]" % bad))
        return 0 if bad == 0 else 1

    # ------------------------------------------------ home 姿态
    print("\n[1] home 姿态（LEG_HOME 六条腿，坐标以各自股关节转轴为原点）")
    print("-" * 78)
    print("%-8s %-22s %8s %8s %8s %8s   %-18s %s"
          % ("腿", "足端 (x,y,z)", "d", "角1 股", "角2 膝", "髋_ik",
             "舵机 髋/股/膝", "备注"))
    for i in range(6):
        x, y, z, hip, fem, tib, d, projected, limited, sv, cut = calc(
            l2, l3, i, HOME[i], hip_lim, leg_lim, False)
        notes = []
        if projected:
            notes.append("d 越界已投影")
        if limited:
            notes.append("关节撞 ±90°")
        if any(cut):
            notes.append("舵机限幅!")
            bad += 1
        print("%-8s (%5.1f,%5.1f,%5.1f)  %8.2f %8.2f %8.2f %8.2f   %5.1f/%5.1f/%5.1f  %s"
              % (LEG_NAMES[i], x, y, z, d, fem, tib, hip,
                 sv[0], sv[1], sv[2], " ".join(notes)))
    print("-" * 78)
    print("说明：servo 90° = 装配中位（三个关节都与中性姿态轴对齐）")
    print("      髋 servo = 90 + DIR*(hip-中位)；左腿 DIR=+1、右腿 DIR=-1，")
    print("      所以髋 servo 增大 = 腿朝后扫，前腿 50 / 中腿 90 / 后腿 130。")

    # ------------------------------------------------ 步态包络
    if args.stride > 0.0:
        env = [[1e9, -1e9] for _ in range(3)]
        d_lo, d_hi = 1e9, -1e9
        hits = []
        phases = 40
        for sgn in (-1.0, 1.0):
            stride = sgn * args.stride
            for k in range(phases):
                phase = k / phases
                for i in range(6):
                    hx, hy, hz = HOME[i]
                    x, y, z = hx, hy, hz
                    if phase < 0.5:
                        swinging = GROUP[i] == 1
                        local = phase / 0.5
                    else:
                        swinging = GROUP[i] == 0
                        local = (phase - 0.5) / 0.5
                    if swinging:
                        x += (-stride * 0.5) + stride * local
                        z += args.lift * math.sin(math.pi * local)
                    else:
                        x += (stride * 0.5) - stride * local
                    hip, fem, tib, d, _p, _l = ik(l2, l3, x, y, z)
                    sv, cut = servo_of(i, hip, fem, tib, hip_lim, leg_lim)
                    for j in range(3):
                        env[j][0] = min(env[j][0], sv[j])
                        env[j][1] = max(env[j][1], sv[j])
                        if cut[j]:
                            hits.append((stride, k, LEG_NAMES[i], j, sv[j]))
                    d_lo, d_hi = min(d_lo, d), max(d_hi, d)

        print("\n[2] 步态包络（stride = ±%.1f mm，lift = %.1f mm，%d 帧）"
              % (args.stride, args.lift, phases))
        print("-" * 78)
        names = ["髋", "股", "膝"]
        for j in range(3):
            print("  %s servo：%7.2f ~ %7.2f 度" % (names[j], env[j][0], env[j][1]))
        print("  d 范围：%7.2f ~ %7.2f mm（工作空间 %.2f ~ %.2f）"
              % (d_lo, d_hi, r_min, r_max))
        print("-" * 78)
        if hits:
            print("  [警告] %d 处打到软限位，需要减小 stride / lift：" % len(hits))
            for h in hits[:10]:
                print("      stride=%.1f 帧%d %s 关节%d → %.2f 度" % h)
            bad += len(hits)
        else:
            print("  全部在软限位内，没有截断。")

    print("\n结论：%s" % ("全部通过 [PASS]" if bad == 0 else "存在 %d 处问题 [FAIL]" % bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
