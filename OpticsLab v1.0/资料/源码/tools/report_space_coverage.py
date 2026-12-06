"""Re-run physical checks and write the coverage report only when every check passes."""
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from src import axis_model, space_recipes as catalog
from src.experiments import THEMES
from src.space_model import LABELS
from test_space_recipes import MEASUREMENTS, RecipeBenchTests


def inventory(scene):
    """Keep the parts list compact even for the 24-slice liquid-crystal model."""
    from itertools import groupby
    parts = []
    for kind, group in groupby(scene.elements, key=lambda e: e.kind):
        count = sum(1 for _ in group)
        parts.append(LABELS[kind] if count == 1 else f'{LABELS[kind]} × {count}')
    return '、'.join(parts)


def main():
    MEASUREMENTS.clear()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RecipeBenchTests)
    outcome = unittest.TextTestRunner().run(suite)
    if not outcome.wasSuccessful():
        return 1
    missing = set(catalog.RECIPES)-set(MEASUREMENTS)
    if missing:
        raise RuntimeError(f'缺少定量验证的预设：{sorted(missing)}')
    counts = Counter(item[0] for item in catalog.COVERAGE.values())
    lines = ['# 三维自由搭建核验', '',
             f'旧轴向工作台的 {len(axis_model.PRESETS)} 个预设全部有可编辑的空间光路。下表记录了 {len(catalog.RECIPES)} 个空间配方与相机测量。', '',
             f'原有 {sum(counts.values())} 个教学专题中，{counts[catalog.CORE]} 个已检验主要教学现象，{counts[catalog.PARTIAL]} 个已检验部分现象，{counts[catalog.DEDICATED]} 个使用原专用实验。每个专题按原实验键只统计一次。', '',
             '在三维工作台选择下列预设即可搭建，可继续移动和旋转元件、调参数、切换探测面。相机吸收光束。透射观察面只读出该平面的强度，让光继续传播。功率以光源总功率为 1，长度单位为 mm。', '',
             '## 原轴向预设与定量实测', '',
             '原共面的圆瞳与透镜、光栅与第一个探针相距 0.010 mm，以确定器件先后。八个预设的元件类型、间距、JSON 往返及以下观测量均有测试。', '']
    for index, (name, make) in enumerate(catalog.RECIPES.items()):
        if index==len(axis_model.PRESETS):
            lines.extend(['', '## 其他可搭建的实验', ''])
        test, measurement = MEASUREMENTS[name]
        lines.extend([f'### {name}', '', f'所需元件为{inventory(make())}。', '',
                      measurement, '', f'测试 `{test}`。', ''])
    lines.extend(['## 原 61 个专题逐项对照', '',
                  '“核心现象已核验”表示自由搭建的实测通过本页列出的物理判据。条目中的未覆盖内容保留在原专题，完整教学界面和每种扫描模式未作等价承诺。', ''])
    for theme in THEMES:
        lines.extend([f'### {theme.name}', '', '| 原实验键 | 原实验名称 | 空间工作台结果 | 对应配方 | 可验证现象与范围 |',
                      '| --- | --- | --- | --- | --- |'])
        for exp in theme.experiments:
            verdict, name, detail = catalog.COVERAGE[exp.key]
            lines.append(f'| `{exp.key}` | {exp.name} | {verdict} | {name or "—"} | {detail} |')
        lines.append('')
    lines.extend(['## 复核', '', '在 `资料/源码` 目录，运行以下命令重算全部配方及本页。只有所有定量测试通过后才会更新报告。', '',
                  '```text', 'python tools/report_space_coverage.py', '```', '',
                  '测试位于 `tests/test_space_recipes.py`。光斑位置和强度取自相机像素，有限的像素和采样窗会产生离散误差。薄透镜和传播采用近轴近似。薄膜叠层采用无损正入射模型。', ''])
    destination = ROOT.parent / '自由搭建核验.md'
    destination.write_text('\n'.join(lines), encoding='utf-8')
    print(f'{len(catalog.RECIPES)} 个配方，{sum(counts.values())} 个原实验，{destination.name}')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
