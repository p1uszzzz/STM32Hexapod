/**
  ******************************************************************************
  * @file    uart_cmd.c
  * @brief   USART1 串口指令台：直接按“通道 + 角度”驱动 PCA9685
  ******************************************************************************
  * 设计要点：
  *   1. 纯轮询，不用中断：主循环里 UartCmd_Poll() 查 RXNE 标志读 DR，
  *      不占用 USART1 的 NVIC，也不和 HAL 的收发状态机打架。
  *   2. 一层薄协议：一行一条命令，\r 或 \n 结束，支持退格。
  *   3. 这一层是“裸通道”：直接 PCA9685_Set_Servo_Angle(ch, deg)，
  *      不做软限位、不做 IK 换算——专门用来单独验证某一个舵机。
  ******************************************************************************
  */

#include "uart_cmd.h"
#include "pca9685.h"
#include "gait.h"

#include <string.h>

/* ========================== 可调参数 ========================== */

#define UART_CMD_LINE_MAX   48u   /* 一行最长字符数（含结束符） */
#define UART_CMD_CH_NUM     18u   /* 0~17：1 号板 0~8，2 号板 9~17 */
#define UART_CMD_ANG_MIN    0
#define UART_CMD_ANG_MAX    180

/* ========================== 模块状态 ========================== */

static UART_HandleTypeDef *s_uart = 0;
static char    s_line[UART_CMD_LINE_MAX];
static uint8_t s_len = 0;
static uint8_t s_overflow = 0;

/* ========================== 小工具 ============================ */

static const char *skip_spaces(const char *p)
{
    while (*p == ' ' || *p == '\t') p++;
    return p;
}

/* 匹配关键字（忽略大小写），并要求后面紧跟空格或行尾；成功返回关键字后的位置 */
static const char *kw(const char *p, const char *word)
{
    const char *q = p;

    while (*word)
    {
        char a = *q;
        if (a >= 'A' && a <= 'Z') a = (char)(a - 'A' + 'a');
        if (a != *word) return 0;
        q++;
        word++;
    }
    if (*q != 0 && *q != ' ' && *q != '\t') return 0;
    return q;
}

/* 解析一个非负整数；失败返回 0，成功把指针推进到数字之后 */
static uint8_t parse_uint(const char **pp, int32_t *out)
{
    const char *p = skip_spaces(*pp);
    int32_t v = 0;

    if (*p < '0' || *p > '9') return 0;
    while (*p >= '0' && *p <= '9')
    {
        v = v * 10 + (int32_t)(*p - '0');
        if (v > 100000) return 0;       /* 防溢出 */
        p++;
    }
    *out = v;
    *pp  = p;
    return 1;
}

static char *append_str(char *d, const char *s)
{
    while (*s) *d++ = *s++;
    return d;
}

static char *append_uint(char *d, uint16_t v)
{
    char tmp[6];
    uint8_t n = 0;

    if (v == 0)
    {
        *d++ = '0';
        return d;
    }
    while (v > 0)
    {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0) *d++ = tmp[--n];
    return d;
}

/* 解析一个有符号整数；失败返回 0 */
static uint8_t parse_int(const char **pp, int32_t *out)
{
    const char *p = skip_spaces(*pp);
    int32_t v = 0;
    uint8_t neg = 0;

    if (*p == '-') { neg = 1; p++; }
    if (*p < '0' || *p > '9') return 0;
    while (*p >= '0' && *p <= '9')
    {
        v = v * 10 + (int32_t)(*p - '0');
        if (v > 100000) return 0;
        p++;
    }
    *out = neg ? -v : v;
    *pp  = p;
    return 1;
}

/* 追加一个带符号整数 */
static char *append_int(char *d, int32_t v)
{
    if (v < 0) { *d++ = '-'; v = -v; }
    return append_uint(d, (uint16_t)v);
}

/* 解析一个定点小数（支持 -12 / 3.5 / -0.25），内部按 0.001 精度累加 */
static uint8_t parse_float(const char **pp, float *out)
{
    const char *p = skip_spaces(*pp);
    int32_t ip = 0, fp = 0, scale = 1;
    uint8_t neg = 0, has_digit = 0;

    if (*p == '-') { neg = 1; p++; }
    while (*p >= '0' && *p <= '9')
    {
        ip = ip * 10 + (int32_t)(*p - '0');
        if (ip > 100000) return 0;
        p++;
        has_digit = 1;
    }
    if (*p == '.')
    {
        p++;
        while (*p >= '0' && *p <= '9' && scale < 1000)
        {
            fp = fp * 10 + (int32_t)(*p - '0');
            scale *= 10;
            p++;
            has_digit = 1;
        }
    }
    if (!has_digit) return 0;

    {
        float v = (float)ip + (float)fp / (float)scale;
        *out = neg ? -v : v;
    }
    *pp = p;
    return 1;
}

/* 追加一个保留 1 位小数的定点数（串口回显用，避免 printf 浮点开销） */
static char *append_f1(char *d, float v)
{
    int32_t t;
    int32_t ip;
    int32_t fp;

    if (v < 0.0f) { *d++ = '-'; v = -v; }
    t  = (int32_t)(v * 10.0f + 0.5f);
    ip = t / 10;
    fp = t % 10;
    d  = append_int(d, ip);
    *d++ = '.';
    *d++ = (char)('0' + fp);
    return d;
}

/* ========================== 文本输出 ========================== */

static void send(const char *s)
{
    if (s_uart != 0 && s != 0)
    {
        HAL_UART_Transmit(s_uart, (uint8_t *)s, (uint16_t)strlen(s), 50u);
    }
}

static void send_help(void)
{
    send("\r\n---- Servo console (USART1, 115200 8N1) ----\r\n");
    send("  <ch> <deg>   single channel: ch 0..17, deg 0..180   e.g. 5 120\r\n");
    send("  all <deg>    all 18 channels                          e.g. all 90\r\n");
    send("  zero         all 18 channels to 90 deg (neutral)\r\n");
    send("  help | ?     this message\r\n");
    send("  -- gait layer (Core/Src/gait.c) --\r\n");
    send("  home                 slow stand: Gait_HomeSlow(40,15) from all-90\r\n");
    send("  homefast             Gait_Home(): jump to LEG_HOME at once\r\n");
    send("  init                 Gait_Init(): init + slow home\r\n");
    send("  foot <leg> <x> <y> <z>   Gait_SetFoot(), mm, origin = femur pivot\r\n");
    send("                       e.g. foot 2 0 117.2 -75.2\r\n");
    send("  joint <leg> <hip> <fem> <tib>  Gait_SetJointAngles(), deg, +-90\r\n");
    send("                       e.g. joint 1 50 74 72\r\n");
    send("  step <stride> <lift> <phase>  one tripod frame, phase 0..1\r\n");
    send("                       e.g. step 30 10 0.25\r\n");
    send("  walk <n> <stride> <lift>      blocking walk, n=1..20 (slow!)\r\n");
    send("                       e.g. walk 2 30 10\r\n");
    send("  -- calibration (ram only, lost on power off) --\r\n");
    send("  mid <leg> <joint> <deg>   IK angle at servo 90   e.g. mid 1 1 -5\r\n");
    send("  dir <leg> <joint> <1|-1>  servo direction        e.g. dir 4 0 1\r\n");
    send("  trim <ch> <deg>           per-channel offset, +-30   e.g. trim 2 -4\r\n");
    send("  show         print mid / dir / trim table\r\n");
    send("  reset        restore default calibration\r\n");
    send("  ch = (leg-1)*3 + joint, joint 0=hip 1=femur 2=tibia\r\n");
    send("  board1: ch 0..8 , board2: ch 9..17\r\n");
    send("--------------------------------------------\r\n");
}

/* 提示 + 回显一层，便于确认命令收到了 */
static void send_ok_ch(uint8_t ch, uint8_t deg)
{
    char buf[32];
    char *d = buf;

    d = append_str(d, "OK ch=");
    d = append_uint(d, ch);
    d = append_str(d, " deg=");
    d = append_uint(d, deg);
    d = append_str(d, "\r\n");
    *d = 0;
    send(buf);
}

/* ========================== 命令执行 ========================== */

static void exec_single(const char *p)
{
    int32_t ch = 0, deg = 0;

    if (!parse_uint(&p, &ch) || !parse_uint(&p, &deg))
    {
        send("ERR: usage  <ch 0..17> <deg 0..180>\r\n");
        return;
    }
    p = skip_spaces(p);
    if (*p != 0)
    {
        send("ERR: too many arguments\r\n");
        return;
    }
    if (ch < 0 || ch >= (int32_t)UART_CMD_CH_NUM)
    {
        send("ERR: channel must be 0..17\r\n");
        return;
    }
    if (deg < UART_CMD_ANG_MIN || deg > UART_CMD_ANG_MAX)
    {
        send("ERR: angle must be 0..180\r\n");
        return;
    }

    PCA9685_Set_Servo_Angle((uint8_t)ch, (uint8_t)deg);
    send_ok_ch((uint8_t)ch, (uint8_t)deg);
}

static void exec_all(const char *p)
{
    int32_t deg = 0;
    uint8_t i;

    if (!parse_uint(&p, &deg) || *skip_spaces(p) != 0)
    {
        send("ERR: usage  all <deg 0..180>\r\n");
        return;
    }
    if (deg < UART_CMD_ANG_MIN || deg > UART_CMD_ANG_MAX)
    {
        send("ERR: angle must be 0..180\r\n");
        return;
    }
    for (i = 0; i < UART_CMD_CH_NUM; i++)
    {
        PCA9685_Set_Servo_Angle(i, (uint8_t)deg);
    }
    send("OK all -> ");
    {
        char buf[8];
        char *d = append_uint(buf, (uint16_t)deg);
        d = append_str(d, "\r\n");
        *d = 0;
        send(buf);
    }
}

/* mid <leg 1..6> <joint 0..2> <deg>：改“该关节舵机 90° 对应的 IK 角” */
static void exec_mid(const char *p)
{
    int32_t leg = 0, joint = 0, deg = 0;
    char buf[48];
    char *d;

    if (!parse_uint(&p, &leg) || !parse_uint(&p, &joint) || !parse_int(&p, &deg)
        || *skip_spaces(p) != 0)
    {
        send("ERR: usage  mid <leg 1..6> <joint 0..2> <deg>\r\n");
        return;
    }
    if (leg < 1 || leg > (int32_t)LEG_NUM || joint > 2 || deg < -180 || deg > 180)
    {
        send("ERR: mid args out of range\r\n");
        return;
    }
    Gait_SetMid((uint8_t)leg, (uint8_t)joint, (float)deg);

    d = append_str(buf, "OK mid L");
    d = append_uint(d, (uint16_t)leg);
    d = append_str(d, " J");
    d = append_uint(d, (uint16_t)joint);
    d = append_str(d, " = ");
    d = append_int(d, deg);
    d = append_str(d, " (send home to apply)\r\n");
    *d = 0;
    send(buf);
}

/* dir <leg 1..6> <joint 0..2> <1|-1>：改舵机转向 */
static void exec_dir(const char *p)
{
    int32_t leg = 0, joint = 0, dir = 0;
    char buf[48];
    char *d;

    if (!parse_uint(&p, &leg) || !parse_uint(&p, &joint) || !parse_int(&p, &dir)
        || *skip_spaces(p) != 0)
    {
        send("ERR: usage  dir <leg 1..6> <joint 0..2> <1|-1>\r\n");
        return;
    }
    if (leg < 1 || leg > (int32_t)LEG_NUM || joint > 2 || (dir != 1 && dir != -1))
    {
        send("ERR: dir args out of range\r\n");
        return;
    }
    Gait_SetDir((uint8_t)leg, (uint8_t)joint, (int8_t)dir);

    d = append_str(buf, "OK dir L");
    d = append_uint(d, (uint16_t)leg);
    d = append_str(d, " J");
    d = append_uint(d, (uint16_t)joint);
    d = append_str(d, " = ");
    d = append_int(d, dir);
    d = append_str(d, "\r\n");
    *d = 0;
    send(buf);
}

/* trim <ch 0..17> <deg -30..30>：单路微调 */
static void exec_trim(const char *p)
{
    int32_t ch = 0, deg = 0;
    char buf[40];
    char *d;

    if (!parse_uint(&p, &ch) || !parse_int(&p, &deg) || *skip_spaces(p) != 0)
    {
        send("ERR: usage  trim <ch 0..17> <deg -30..30>\r\n");
        return;
    }
    if (ch < 0 || ch >= (int32_t)UART_CMD_CH_NUM || deg < -30 || deg > 30)
    {
        send("ERR: trim args out of range\r\n");
        return;
    }
    Gait_SetTrim((uint8_t)ch, (int8_t)deg);

    d = append_str(buf, "OK trim ch=");
    d = append_uint(d, (uint16_t)ch);
    d = append_str(d, " = ");
    d = append_int(d, deg);
    d = append_str(d, "\r\n");
    *d = 0;
    send(buf);
}

/* show：打印 6 条腿的 mid / dir 以及 18 路 trim */
static void exec_show(void)
{
    char buf[128];
    char *d;
    uint8_t leg, joint;

    send("cal:  leg  mid(hip,fem,tib)      dir(hip,fem,tib)\r\n");
    for (leg = 1; leg <= LEG_NUM; leg++)
    {
        d = append_str(buf, "      L");
        d = append_uint(d, leg);
        d = append_str(d, "   mid ");
        for (joint = 0; joint < 3; joint++)
        {
            d = append_int(d, (int32_t)(Gait_GetMid(leg, joint) + 0.5f));
            if (joint < 2) *d++ = ',';
        }
        d = append_str(d, "        dir ");
        for (joint = 0; joint < 3; joint++)
        {
            d = append_int(d, Gait_GetDir(leg, joint));
            if (joint < 2) *d++ = ',';
        }
        d = append_str(d, "\r\n");
        *d = 0;
        send(buf);
    }

    d = append_str(buf, "trim: ");
    for (joint = 0; joint < UART_CMD_CH_NUM; joint++)
    {
        d = append_int(d, Gait_GetTrim(joint));
        if (joint < UART_CMD_CH_NUM - 1u) *d++ = ' ';
    }
    d = append_str(d, "\r\n");
    *d = 0;
    send(buf);
}

/* foot <leg> <x> <y> <z>：调 Gait_SetFoot()，足端坐标 mm，原点 = 该腿股关节转轴 */
static void exec_foot(const char *p)
{
    int32_t leg = 0;
    float x = 0.0f, y = 0.0f, z = 0.0f;
    char buf[72];
    char *d;

    if (!parse_uint(&p, &leg) || !parse_float(&p, &x) || !parse_float(&p, &y)
        || !parse_float(&p, &z) || *skip_spaces(p) != 0)
    {
        send("ERR: usage  foot <leg 1..6> <x> <y> <z>   (mm)\r\n");
        return;
    }
    if (leg < 1 || leg > (int32_t)LEG_NUM)
    {
        send("ERR: leg must be 1..6\r\n");
        return;
    }
    if (x < -400.0f || x > 400.0f || y < -400.0f || y > 400.0f
        || z < -400.0f || z > 400.0f)
    {
        send("ERR: coordinate must be inside +-400 mm\r\n");
        return;
    }

    Gait_SetFoot((uint8_t)leg, x, y, z);

    d = append_str(buf, "OK foot L");
    d = append_uint(d, (uint16_t)leg);
    d = append_str(d, " (");
    d = append_f1(d, x);
    *d++ = ',';
    d = append_f1(d, y);
    *d++ = ',';
    d = append_f1(d, z);
    d = append_str(d, ")\r\n");
    *d = 0;
    send(buf);
}

/* joint <leg> <hip> <femur> <tibia>：调 Gait_SetJointAngles()，单位度 */
static void exec_joint(const char *p)
{
    int32_t leg = 0;
    float hip = 0.0f, fem = 0.0f, tib = 0.0f;
    char buf[72];
    char *d;

    if (!parse_uint(&p, &leg) || !parse_float(&p, &hip) || !parse_float(&p, &fem)
        || !parse_float(&p, &tib) || *skip_spaces(p) != 0)
    {
        send("ERR: usage  joint <leg 1..6> <hip> <femur> <tibia>   (deg)\r\n");
        return;
    }
    if (leg < 1 || leg > (int32_t)LEG_NUM)
    {
        send("ERR: leg must be 1..6\r\n");
        return;
    }
    if (hip < -120.0f || hip > 120.0f || fem < -90.0f || fem > 90.0f
        || tib < -90.0f || tib > 90.0f)
    {
        send("ERR: hip +-120, femur/tibia +-90\r\n");
        return;
    }

    Gait_SetJointAngles((uint8_t)leg, hip, fem, tib);

    d = append_str(buf, "OK joint L");
    d = append_uint(d, (uint16_t)leg);
    d = append_str(d, " (");
    d = append_f1(d, hip);
    *d++ = ',';
    d = append_f1(d, fem);
    *d++ = ',';
    d = append_f1(d, tib);
    d = append_str(d, ")\r\n");
    *d = 0;
    send(buf);
}

/* step <stride> <lift> <phase>：调 Gait_TripodStep()，单帧三角步态 */
static void exec_step(const char *p)
{
    float stride = 0.0f, lift = 0.0f, phase = 0.0f;
    char buf[72];
    char *d;

    if (!parse_float(&p, &stride) || !parse_float(&p, &lift)
        || !parse_float(&p, &phase) || *skip_spaces(p) != 0)
    {
        send("ERR: usage  step <stride mm> <lift mm> <phase 0..1>\r\n");
        return;
    }
    if (stride < 0.0f || stride > 60.0f || lift < 0.0f || lift > 40.0f
        || phase < 0.0f || phase > 1.0f)
    {
        send("ERR: stride 0..60, lift 0..40, phase 0..1\r\n");
        return;
    }

    Gait_TripodStep(stride, lift, phase);

    d = append_str(buf, "OK step stride=");
    d = append_f1(d, stride);
    d = append_str(d, " lift=");
    d = append_f1(d, lift);
    d = append_str(d, " phase=");
    d = append_f1(d, phase);
    d = append_str(d, "\r\n");
    *d = 0;
    send(buf);
}

/* walk <n> <stride> <lift>：调 Gait_WalkSteps()，阻塞，n 步 × 约 0.2 s */
static void exec_walk(const char *p)
{
    int32_t n = 0;
    float stride = 0.0f, lift = 0.0f;

    if (!parse_uint(&p, &n) || !parse_float(&p, &stride) || !parse_float(&p, &lift)
        || *skip_spaces(p) != 0)
    {
        send("ERR: usage  walk <n 1..20> <stride mm> <lift mm>\r\n");
        return;
    }
    if (n < 1 || n > 20 || stride < 0.0f || stride > 60.0f
        || lift < 0.0f || lift > 40.0f)
    {
        send("ERR: n 1..20, stride 0..60, lift 0..40\r\n");
        return;
    }

    send("OK walk start (blocking, about 200 ms per step)\r\n");
    Gait_WalkSteps((int)n, stride, lift);
    send("OK walk done\r\n");
}

static void exec_line(char *line)
{
    const char *p = skip_spaces(line);

    if (*p == 0) return;                       /* 空行 */

    /* 以数字开头：单通道命令 */
    if (*p >= '0' && *p <= '9')
    {
        exec_single(p);
        return;
    }

    /* 关键字命令 */
    if (kw(p, "help") || kw(p, "?")) { send_help(); return; }

    if (kw(p, "home"))
    {
        Gait_HomeSlow(40, 15);                 /* 从全 90° 分 40 步缓慢站起 */
        send("OK home (slow 40x15ms)\r\n");
        return;
    }

    if (kw(p, "homefast"))
    {
        Gait_Home();                           /*  instantaneous jump */
        send("OK home (fast)\r\n");
        return;
    }

    if (kw(p, "init"))
    {
        Gait_Init();                           /* 初始化 + slow home */
        send("OK init (slow home applied)\r\n");
        return;
    }

    if (kw(p, "foot"))  { exec_foot(p + 4);  return; }
    if (kw(p, "joint")) { exec_joint(p + 5); return; }
    if (kw(p, "step"))  { exec_step(p + 4);  return; }
    if (kw(p, "walk"))  { exec_walk(p + 4);  return; }

    if (kw(p, "zero"))
    {
        exec_all("90");
        return;
    }

    if (kw(p, "all"))
    {
        exec_all(p + 3);
        return;
    }

    if (kw(p, "mid"))  { exec_mid(p + 3);  return; }
    if (kw(p, "dir"))  { exec_dir(p + 3);  return; }
    if (kw(p, "trim")) { exec_trim(p + 4); return; }
    if (kw(p, "show")) { exec_show();      return; }

    if (kw(p, "reset"))
    {
        Gait_CalReset();
        send("OK cal reset (send home to apply)\r\n");
        return;
    }

    send("ERR: unknown command, type 'help'\r\n");
}

/* ========================== 对外接口 ========================== */

void UartCmd_SendStr(const char *str)
{
    send(str);
}

void UartCmd_Init(UART_HandleTypeDef *huart)
{
    s_uart     = huart;
    s_len      = 0;
    s_overflow = 0;

    send("\r\n=== STM32Hexapod servo console ===\r\n");
    send("USART1 ready, 115200 8N1.\r\n");
    send_help();
}

void UartCmd_Poll(void)
{
    if (s_uart == 0) return;

    /* 先清溢出：ORE 置位后 RXNE 不再更新，串口会“卡死” */
    if (__HAL_UART_GET_FLAG(s_uart, UART_FLAG_ORE))
    {
        __HAL_UART_CLEAR_OREFLAG(s_uart);
    }

    while (__HAL_UART_GET_FLAG(s_uart, UART_FLAG_RXNE))
    {
        char c = (char)(s_uart->Instance->DR & 0xFFu);

        if (c == '\r' || c == '\n')
        {
            if (s_overflow)                /* 该行超长：丢弃并提示 */
            {
                s_overflow = 0;
                s_len = 0;
                send("ERR: line too long\r\n");
                continue;
            }
            if (s_len == 0) continue;      /* 空行忽略 */

            s_line[s_len] = 0;
            s_len = 0;
            exec_line(s_line);
        }
        else if (c == 8 || c == 127)       /* 退格 / DEL */
        {
            if (s_len > 0) s_len--;
        }
        else if ((uint8_t)c >= 32u)        /* 只收可见字符 */
        {
            if (s_len < UART_CMD_LINE_MAX - 1u)
            {
                s_line[s_len++] = c;
            }
            else
            {
                s_overflow = 1;
            }
        }
    }
}
