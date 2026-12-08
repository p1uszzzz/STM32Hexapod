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
    send("  home         calibrated home pose (gait layer)\r\n");
    send("  zero         all 18 channels to 90 deg (neutral)\r\n");
    send("  help | ?     this message\r\n");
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
        Gait_Home();                           /* 走标定好的角度层 */
        send("OK home\r\n");
        return;
    }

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
