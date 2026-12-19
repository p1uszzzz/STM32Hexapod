#include "gait.h"
#include "leg_ik.h"
#include "pca9685.h"
#include "main.h"      /* 用到 HAL_Delay */
#include <math.h>

/* 若编译器报 M_PI 未定义，取消下面这行注释 */
/* #define M_PI 3.14159265358979323846f */

#ifndef DEG2RAD
#define DEG2RAD  0.0174532925f   /* 度 → 弧度，单腿角度接口用 */
#endif

/* ========================================================================
 * 6 条腿的 home 位置（相对“该腿股关节转轴中心”，单位 mm）
 * ------------------------------------------------------------------------
 * 坐标系：x 向前，y 向左，z 向上（足端在下方，所以 z 为负）
 * 腿编号：1=前左, 2=中左, 3=后左, 4=前右, 5=中右, 6=后右
 *
 * 【怎么来的】极坐标给出：每腿径向 r = 117.2 mm、高 z = −75.2 mm，
 * 腿平面朝向 ψ = 50° / 90° / 130°（左 1~3 腿），右 4~6 腿镜像成 −ψ。
 * 对应 IK 角：股关节 ∠1 = 74°，膝关节 ∠2 = 72°。
 *
 * 【为什么 x/y 这么填】IK 里 hip = atan2(y, x)：hip=0 腿朝正前方、
 * hip=+90° 腿朝正左方。所以 x 必须是“前后”、y 才是“左右”，填反了
 * 髋关节会顶到 0°/180°（旧表就是这个问题，见《代码修改指导手册》M5）。
 *
 * 上电实测（本表 + 下文角度层，股关节 DIR_FEMUR = −1）：servo = 髋 / 股 / 膝
 *   1 前左 ( 75.3, 89.7,-75.2) →  50.0 /  16.1 / 162.1
 *   2 中左 (  0.0,117.2,-75.2) →  90.0 /  16.0 / 162.0
 *   3 后左 (-75.3, 89.7,-75.2) → 130.0 /  16.1 / 162.1
 *   4 前右 ( 75.3,-89.7,-75.2) →  50.0 /  16.1 / 162.1
 *   5 中右 (  0.0,-117.2,-75.2) →  90.0 /  16.0 / 162.0
 *   6 后右 (-75.3,-89.7,-75.2) → 130.0 /  16.1 / 162.1
 * 全部落在软限位内，无一路被限幅。
 * 注意：髋 servo 增大 = 腿朝后扫（实测），所以前腿 50°、后腿 130°。
 * ======================================================================== */
static const FootPos LEG_HOME[LEG_NUM] = {
    { 75.3f,  89.7f, -75.2f},  /* 1 前左 */
    {  0.0f, 117.2f, -75.2f},  /* 2 中左 */
    {-75.3f,  89.7f, -75.2f},  /* 3 后左 */
    { 75.3f, -89.7f, -75.2f},  /* 4 前右 */
    {  0.0f,-117.2f, -75.2f},  /* 5 中右 */
    {-75.3f, -89.7f, -75.2f},  /* 6 后右 */
};

/* ========================================================================
 * 三角步态分组
 * ------------------------------------------------------------------------
 * A 组（1）：腿 1、3、5；B 组（0）：腿 2、4、6
 * 数组下标 0~5 对应腿 1~6
 * ======================================================================== */
static const uint8_t GROUP[LEG_NUM] = {1, 0, 1, 0, 1, 0};

/* ========================================================================
 * 改动点 1：每条腿三个关节对应的“逻辑通道号”（0~17）
 * ------------------------------------------------------------------------
 * PCA9685_Set_Servo_Angle 接收的是 0~17：
 *   0~8  → 板1 的 0~8 通道（腿 1~3）
 *   9~17 → 板2 的 0~8 通道（腿 4~6）
 * 每腿 3 通道依次为 髋 / 股 / 膝。
 * 若实际接线不同，只改这三张表即可。
 * ======================================================================== */
static const uint8_t CH_HIP[LEG_NUM]   = {0, 3, 6,  9, 12, 15};
static const uint8_t CH_FEMUR[LEG_NUM] = {1, 4, 7, 10, 13, 16};
static const uint8_t CH_TIBIA[LEG_NUM] = {2, 5, 8, 11, 14, 17};

/* ========================================================================
 * 改动点 2 / 3 / 4：IK 角度（弧度）→ 舵机 0~180 角度
 * ------------------------------------------------------------------------
 * 现场实测口径（《舵机接线与安装手册》装配说明）：所有舵机 90° 时
 * 整条腿竖直向上，即 舵机 90° = 中性姿态；
 * π/2（即 LEG_JOINT_MAX_RAD）对应舵机 180° 一侧。
 * 所以三个关节统一为：servo = 90 + DIR × IK角，再做 trim 与软限位。
 * 髋关节例外：舵机 90° 时腿指向该腿正外侧，左腿 hip_ik = +90°、
 * 右腿镜像 = −90°，因此中位锚点按腿侧取 ±90°。
 * ======================================================================== */
#define SERVO_MID_DEG    90.0f    /* 舵机机械中位 */

/* 软限位（M3）：MG90S 别顶到机械死点。
 * 股 / 膝要放宽到 5~175，因为按“90° = 腿竖直向上”的口径，
 * 正常站立姿态就落在 160 附近（见下面 home 表），限 15~165 会把腿夹住。 */
#define HIP_MIN_DEG      15.0f
#define HIP_MAX_DEG     165.0f
#define LEG_MIN_DEG       5.0f
#define LEG_MAX_DEG     175.0f

/* servo 90° 时该关节的 IK 角（中位锚点）的默认值，见 cal_reset() */

/* 髋：servo 90° 时腿指向正侧方，左腿 hip_ik = +90°，右腿镜像 = −90° */
#define HIP_MID_LEFT     90.0f
#define HIP_MID_RIGHT   -90.0f

/* ------------------------------------------------------------------------
 * 可在线校准的映射参数（掉电丢失，校准完把数值抄回函数 Gait_CalReset 里）
 *
 *   s_mid[腿][关节]：该关节舵机 90° 时对应的 IK 角（中位锚点）
 *   s_dir[腿][关节]：+1 / −1，舵机角增大时 IK 角是变大还是变小
 *   s_trim[通道]   ：摇臂安装误差的微调，±30° 以内
 *
 *   舵机方向实测（把舵机立在桌上、摇臂朝自己，从上往下看逆时针 0→180）：
 *     股 / 膝：90° = 摇臂竖直向上；角度增大 = 朝身体内侧收 / 膝盖折起
 *     髋     ：90° = 摇臂水平指向外侧；角度增大 = 整条腿朝后扫
 *   因此髋：左腿 servo = 90 + (hip − 90) = hip        ⇒ DIR = +1，mid = +90
 *           右腿 servo = 90 − (hip + 90) = −hip       ⇒ DIR = −1，mid = −90
 *   股：∠1 从 0 往大 = 腿从竖直往外倒，舵机要往小走 ⇒ DIR = −1
 *   膝：∠2 从 0 往大 = 膝盖折起，舵机往大走      ⇒ DIR = +1
 * ------------------------------------------------------------------------ */
static float  s_mid[LEG_NUM][3];
static int8_t s_dir[LEG_NUM][3];
static int8_t s_trim[18];
static uint8_t s_cal_ready = 0;

static void cal_reset(void) {
    uint8_t i;
    for (i = 0; i < LEG_NUM; i++) {
        uint8_t left = (i < 3) ? 1u : 0u;
        s_mid[i][0] = left ? HIP_MID_LEFT : HIP_MID_RIGHT; /* 髋 */
        s_mid[i][1] = 0.0f;                                /* 股 */
        s_mid[i][2] = 0.0f;                                /* 膝 */
        s_dir[i][0] = left ? 1 : -1;
        s_dir[i][1] = -1;
        s_dir[i][2] = 1;
    }
    for (i = 0; i < 18; i++) {
        s_trim[i] = 0;
    }
    s_cal_ready = 1;
}

static void cal_ensure(void) {
    if (!s_cal_ready) {
        cal_reset();
    }
}

/* ------------------------------------------------------------------------
 * 通用换算：以“该关节机械中位对应的 IK 角 = midDeg”为锚点做线性映射,将弧度转换为角度
 *   servo = 90 + DIR × (ikDeg − midDeg) + trim，然后限幅到 [minDeg, maxDeg]
 * ------------------------------------------------------------------------ */
static uint8_t joint_angle(uint8_t ch, float ikDeg, int8_t dir, float midDeg,
                           float minDeg, float maxDeg) {
    float servo = SERVO_MID_DEG + (float)dir * (ikDeg - midDeg);
    if (ch < 18) {
        servo += (float)s_trim[ch]; //微调修正
    }
    if (servo < minDeg) servo = minDeg;//低于最小值修正
    if (servo > maxDeg) servo = maxDeg;//高于最大值修正
    return (uint8_t)(servo + 0.5f);
}

/* 髋：左腿 servo = hip，右腿 servo = −hip（servo 增大 = 腿朝后扫） */
static uint8_t hip_angle(int leg, float rad) {
    cal_ensure();
    return joint_angle(CH_HIP[leg], rad * 57.29578f,
                       s_dir[leg][0], s_mid[leg][0],
                       HIP_MIN_DEG, HIP_MAX_DEG);
}

/* 股：∠1 = 0 ⇔ servo 90°；实测装法 DIR_FEMUR = −1，所以 servo = 90 − ∠1（度） */
static uint8_t femur_angle(int leg, float rad) {
    cal_ensure();
    return joint_angle(CH_FEMUR[leg], rad * 57.29578f,
                       s_dir[leg][1], s_mid[leg][1],
                       LEG_MIN_DEG, LEG_MAX_DEG);
}

/* 膝：∠2 = 0 ⇔ servo 90°，所以 servo = 90 + ∠2（度） */
static uint8_t tibia_angle(int leg, float rad) {
    cal_ensure();
    return joint_angle(CH_TIBIA[leg], rad * 57.29578f,
                       s_dir[leg][2], s_mid[leg][2],
                       LEG_MIN_DEG, LEG_MAX_DEG);
}

/* ------------------------------------------------------------------------
 * 把一条腿的三个 IK 角写进对应的三个舵机
 *   i：腿下标 0~5（对外接口的腿号 1~6 减 1）
 * 单腿控制、Gait_Init、Gait_TripodStep 都走这里，保证换算只写一份。
 * ------------------------------------------------------------------------ */
static void write_leg(uint8_t i, LegAngles a) {
    PCA9685_Set_Servo_Angle(CH_HIP[i],   hip_angle(i,   a.hip));
    PCA9685_Set_Servo_Angle(CH_FEMUR[i], femur_angle(i, a.femur));
    PCA9685_Set_Servo_Angle(CH_TIBIA[i], tibia_angle(i, a.tibia));
}

/* ------------------------------------------------------------------------
 * 在线校准接口（串口 mid / dir / trim / show 命令用）
 * 腿号 1~6，关节号 0 髋 / 1 股 / 2 膝；参数非法直接忽略。
 * 注意：改完不会自动动舵机，需要再发 home 或单腿命令才生效。
 * ------------------------------------------------------------------------ */
void Gait_CalReset(void) {
    cal_reset();
}

void Gait_SetMid(uint8_t leg, uint8_t joint, float deg) {
    cal_ensure();
    if (leg < 1 || leg > LEG_NUM || joint > 2) return;
    s_mid[leg - 1][joint] = deg;
}

void Gait_SetDir(uint8_t leg, uint8_t joint, int8_t dir) {
    cal_ensure();
    if (leg < 1 || leg > LEG_NUM || joint > 2) return;
    if (dir != 1 && dir != -1) return;
    s_dir[leg - 1][joint] = dir;
}

void Gait_SetTrim(uint8_t channel, int8_t deg) {
    cal_ensure();
    if (channel > 17) return;
    if (deg < -30) deg = -30;
    if (deg > 30) deg = 30;
    s_trim[channel] = deg;
}

float Gait_GetMid(uint8_t leg, uint8_t joint) {
    cal_ensure();
    if (leg < 1 || leg > LEG_NUM || joint > 2) return 0.0f;
    return s_mid[leg - 1][joint];
}

int8_t Gait_GetDir(uint8_t leg, uint8_t joint) {
    cal_ensure();
    if (leg < 1 || leg > LEG_NUM || joint > 2) return 1;
    return s_dir[leg - 1][joint];
}

int8_t Gait_GetTrim(uint8_t channel) {
    cal_ensure();
    if (channel > 17) return 0;
    return s_trim[channel];
}

/* ========================================================================
 * 函数：Gait_Init
 * 作用：上电初始化，让 6 条腿全部回到 home 位置
 * 用缓慢回位（分步抬升），避免 18 路同时大角度跳变把 5V 电源拉进保护。
 * ======================================================================== */
void Gait_Init(void) {
    Gait_HomeSlow(40, 15);
}

/* ========================================================================
 * 函数：Gait_Home
 * 作用：6 条腿全部回到 LEG_HOME（运行中也可以随时调用）
 * 非阻塞、无延时：只写 18 路舵机目标角度，转动时间由舵机自己决定。
 * ======================================================================== */
void Gait_Home(void) {
    for (uint8_t i = 0; i < LEG_NUM; i++) {
        FootPos p = LEG_HOME[i];
        write_leg(i, inverseKinematics(p.x, p.y, p.z));
    }
}

/* ========================================================================
 * 函数：Gait_HomeSlow
 * 作用：从“全舵机 90°”的装配中位分步缓慢回到 LEG_HOME（阻塞）
 *   steps   ：分几步走（1~200，默认 40）
 *   step_ms ：每步停留毫秒（0~100，默认 15）
 * 用途：上电 / 站起时把 18 路大角度跳变拆成小步电流，避免电源过流保护。
 * ======================================================================== */
void Gait_HomeSlow(uint16_t steps, uint16_t step_ms) {
    if (steps == 0) steps = 1;
    if (steps > 200) steps = 200;
    if (step_ms > 100) step_ms = 100;

    float target_hip[LEG_NUM], target_fem[LEG_NUM], target_tib[LEG_NUM];
    for (uint8_t i = 0; i < LEG_NUM; i++) {
        FootPos p = LEG_HOME[i];
        LegAngles a = inverseKinematics(p.x, p.y, p.z);
        target_hip[i] = a.hip   * 57.29578f;
        target_fem[i] = a.femur * 57.29578f;
        target_tib[i] = a.tibia * 57.29578f;
    }

    for (uint16_t k = 1; k <= steps; k++) {
        float t = (float)k / (float)steps;
        for (uint8_t i = 0; i < LEG_NUM; i++) {
            float mid = (i < 3) ? HIP_MID_LEFT : HIP_MID_RIGHT;
            float hip = mid + (target_hip[i] - mid) * t;
            float fem = target_fem[i] * t;
            float tib = target_tib[i] * t;
            Gait_SetJointAngles((uint8_t)(i + 1), hip, fem, tib);
        }
        HAL_Delay(step_ms);
    }
}

/* ========================================================================
 * 函数：Gait_SetFoot
 * 作用：单腿按足端坐标摆位（IK + 角度层，最常用）
 * ------------------------------------------------------------------------
 * leg  ：腿号 1~6；越界直接返回
 * x/y/z：足端相对该腿股关节转轴中心的坐标，mm（x 前、y 左、z 上）
 * 例：Gait_SetFoot(2, 0.0f, 117.2f, -75.2f);   // 2 号腿摆到 home
 * ======================================================================== */
void Gait_SetFoot(uint8_t leg, float x, float y, float z) {
    if (leg < 1 || leg > LEG_NUM) return;
    write_leg((uint8_t)(leg - 1), inverseKinematics(x, y, z));
}

/* ========================================================================
 * 函数：Gait_SetJointAngles
 * 作用：单腿直接给关节角（跳过 IK，单位：度），标定单个舵机最直观
 * ------------------------------------------------------------------------
 * hip_deg  ：髋方位角，0 = 正前，+90 = 正左
 * femur_deg：股关节 ∠1（相对中性轴，±90）
 * tibia_deg：膝关节 ∠2（相对股连杆延长线，±90）
 * 例：Gait_SetJointAngles(1, 50.0f, 74.0f, 72.0f);
 *     → 舵机 髋 50 / 股 16 / 膝 162（1 号腿的 home）
 * 注意：这里不做工作空间检查，只靠 ±90° 与软限位兜底。
 * ======================================================================== */
void Gait_SetJointAngles(uint8_t leg, float hip_deg, float femur_deg, float tibia_deg) {
    if (leg < 1 || leg > LEG_NUM) return;

    LegAngles a;
    a.hip   = hip_deg   * DEG2RAD;
    a.femur = femur_deg * DEG2RAD;
    a.tibia = tibia_deg * DEG2RAD;

    write_leg((uint8_t)(leg - 1), a);
}

/* ========================================================================
 * 函数：Gait_TripodStep
 * 作用：三角步态的一帧
 * ------------------------------------------------------------------------
 * stride 步幅 mm，lift 抬腿高度 mm，phase 周期进度 0.0~1.0
 *   0~0.5：A 组摆动、B 组支撑
 *   0.5~1：B 组摆动、A 组支撑
 *
 * 实测包络（stride=±30、lift=10、本 home 表、DIR_FEMUR=−1，见 tools/ik_check.py）：
 *   髋 servo 44.8 ~ 135.2，股 servo 9.5 ~ 25.2，膝 servo 149.8 ~ 171.9，
 *   全部在软限位内，无截断。
 * 注意：本几何下“抬腿”会把足端送向工作空间内边界（d 变短，腿被迫伸直），
 *       lift 不宜超过 10~15 mm，否则膝关节会先被 ±90° 限位夹住。
 * ======================================================================== */
void Gait_TripodStep(float stride, float lift, float phase) {
    if (phase < 0.0f) phase = 0.0f;
    if (phase >= 1.0f) phase = 0.999f;

    for (int i = 0; i < LEG_NUM; i++) {
        FootPos home = LEG_HOME[i];
        int isGroupA = GROUP[i];

        int swinging;
        float localPhase;

        if (phase < 0.5f) {
            swinging   = isGroupA;
            localPhase = phase / 0.5f;
        } else {
            swinging   = !isGroupA;
            localPhase = (phase - 0.5f) / 0.5f;
        }

        float x = home.x;
        float y = home.y;
        float z = home.z;

        if (swinging) {
            /* 摆动相：抬腿向前 */
            x += (-stride * 0.5f) + stride * localPhase;
            z += lift * sinf(M_PI * localPhase);
        } else {
            /* 支撑相：贴地向后推 */
            x += ( stride * 0.5f) - stride * localPhase;
        }

        LegAngles a = inverseKinematics(x, y, z);
        write_leg((uint8_t)i, a);
    }
}

/* ========================================================================
 * 函数：Gait_WalkSteps
 * 作用：阻塞式走 n 步（调试用）
 * ------------------------------------------------------------------------
 * 建议 stride 20~30 mm、lift 差异见 Gait_TripodStep 的说明（≤10~15 mm）。
 * ======================================================================== */
void Gait_WalkSteps(int n, float stride, float lift) {
    const int SUB = 20;   /* 每周期细分 20 帧 */

    for (int s = 0; s < n; s++) {
        for (int k = 0; k < SUB; k++) {
            Gait_TripodStep(stride, lift, (float)k / SUB);
            HAL_Delay(10);   /* 10ms × 20 = 200ms 一周期 */
        }
    }
}
