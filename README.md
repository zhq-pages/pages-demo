# pages-demo

GitHub Pages 部署自检页：程序化生成的背景图 + ECharts 折线图，纯静态，无外部依赖。

```
index.html                  页面本体（样式与脚本内联）
assets/bg-contour.webp      程序生成的底图（1920×1080，122 KB）
assets/echarts.min.js       ECharts 5.x，随仓库托管
scripts/make_background.py  底图生成脚本
```

## 底图怎么来的

不依赖任何素材库，全部逐像素计算：

1. 五次插值的 value noise，5 个八度叠加成分形噪声场 `U(x, y)`；
2. 取 `U` 的周期相位，等相位线即等高线；线宽按 `|∇U|` 归一化，所以屏幕上宽度恒定，不随地形陡缓变化；
3. 底色为对角三色渐变，叠加左上柔光、右下压暗与暗角；
4. 2 倍超采样后 LANCZOS 降采样抗锯齿，最后补细微颗粒避免色带。

```bash
python3 -m pip install pillow numpy
python3 scripts/make_background.py
```

## 图表

- 两条序列：访问量、独立访客，30 天模拟数据，固定随机种子，刷新不变；
- 「近 7 天 / 近 30 天」可切换，标题同步更新；
- 坐标轴网格线透明度压到 0.07，序列名标在线末端，不用图例来回对照。

## 部署

仓库根目录即站点根目录，Pages 源设为 `main` 分支 `/` 目录即可，无需构建步骤。
`index.html` 只用相对路径引用 `assets/`，因此项目页与自定义域名下都能正常加载。