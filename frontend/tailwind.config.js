/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // 近黑：侧栏与深色条的唯一底色
        ink: {
          900: "#161616",
          800: "#1f1f1f",
          700: "#2a2a2a",
        },
        // 中性阶，直接采用 IBM Carbon 灰阶（开源，企业级，AA 起步）
        // 层级压缩到暗端：正文用 600 就已经接近纯黑，灰只留给辅助信息。
        // 白底对比度：400 = 3.32（仅边框/图标）500 = 5.74（辅助文字，浅底 4.73 也过）
        //            600 = 15.48（正文）700 = 17.40  800 = 18.10  900 = 19.20
        slate: {
          50: "#f4f4f4",
          100: "#e9e9e9",
          200: "#e0e0e0",
          300: "#c6c6c6",
          400: "#8d8d8d",
          500: "#666666",
          600: "#262626",
          700: "#1f1f1f",
          800: "#161616",
          900: "#0d0d0d",
          950: "#000000",
        },
        // 唯一强调色：Carbon Blue 60。白字 5.00:1，白底当文字也是 5.00:1
        indigo: {
          50: "#edf5ff",
          100: "#d0e2ff",
          200: "#a6c8ff",
          300: "#78a9ff",
          400: "#4589ff",
          500: "#0f62fe",
          600: "#0f62fe",
          700: "#0043ce",
          800: "#002d9c",
        },
        // 语义色保持 V2 的降饱和版本，只在小面积标签里出现
        rose: {
          50: "#fbf2f1",
          100: "#f6e3e1",
          200: "#e8c8c4",
          300: "#d6a8a2",
          400: "#bf827a",
          500: "#a35d55",
          600: "#8b4239",
          700: "#74352d",
          800: "#5d2a23",
        },
        amber: {
          50: "#faf5ea",
          100: "#f4ebd4",
          200: "#e6d4ac",
          300: "#d2b77e",
          400: "#b89657",
          500: "#9a7a3b",
          600: "#7d632f",
          700: "#674e26",
          800: "#533f1f",
        },
        emerald: {
          50: "#eff4f0",
          100: "#dbe9e1",
          200: "#bbd2c5",
          300: "#93b4a3",
          400: "#6d9582",
          500: "#507a67",
          600: "#3e6152",
          700: "#334f43",
          800: "#294137",
        },
        // 边线三档：soft 只做装饰分隔，DEFAULT 做卡片边界，strong 做控件边界
        line: {
          DEFAULT: "#c6c6c6",
          soft: "#e0e0e0",
          strong: "#8d8d8d",
        },
      },
      // Carbon 的直角语言：卡片、按钮、输入框一律 0–2px
      borderRadius: {
        none: "0px",
        sm: "2px",
        DEFAULT: "2px",
        md: "2px",
        lg: "2px",
        xl: "3px",
        "2xl": "3px",
        "3xl": "4px",
        full: "9999px",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "PingFang SC",
          "Microsoft YaHei",
          "Hiragino Sans GB",
          "sans-serif",
        ],
      },
      boxShadow: {
        // 纸面感靠背景分层，不靠阴影；只给浮层留一点
        card: "none",
        pop: "0 2px 6px rgba(0, 0, 0, 0.12), 0 12px 28px -18px rgba(0, 0, 0, 0.3)",
      },
    },
  },
  plugins: [],
};
