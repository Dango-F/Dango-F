#!/usr/bin/python3
"""
生成 GitHub 统计图表的主脚本
基于 jstrieb/github-stats 项目
"""
import asyncio
import os
import re
from xml.sax.saxutils import escape

import aiohttp
from github_stats import Stats


################################################################################
# 辅助函数
################################################################################

def generate_output_folder() -> None:
    """
    如果输出文件夹不存在则创建
    """
    if not os.path.isdir("generated"):
        os.mkdir("generated")


################################################################################
# 图表生成函数
################################################################################

async def generate_overview(s: Stats) -> dict:
    """
    生成统计概览 SVG 图表
    :param s: 用户的 GitHub 统计数据
    """
    with open("templates/overview.svg", "r") as f:
        output = f.read()

    added, deleted = await s.lines_changed
    totals = {
        "stars": await s.stargazers,
        "forks": await s.forks,
        "contributions": await s.total_contributions,
        "lines_changed": added + deleted,
        "views": await s.views,
        "repos": len(await s.repos),
    }
    output = output.replace("{{ name }}", escape(await s.name))
    for key, value in totals.items():
        output = output.replace("{{ " + key + " }}", f"{value:,}")

    generate_output_folder()
    with open("generated/overview.svg", "w") as f:
        f.write(output)
    return totals


async def generate_languages(s: Stats) -> list:
    """
    生成语言统计 SVG 图表
    :param s: 用户的 GitHub 统计数据
    """
    with open("templates/languages.svg", "r") as f:
        output = f.read()

    progress = ""
    lang_list = ""
    sorted_languages = sorted(
        (await s.languages).items(), reverse=True, key=lambda t: t[1].get("size")
    )[:10]
    delay_between = 150
    for i, (lang, data) in enumerate(sorted_languages):
        color = data.get("color")
        color = color if color is not None else "#000000"
        progress += (
            f'<span style="background-color: {color};'
            f'width: {data.get("prop", 0):0.3f}%;" '
            f'class="progress-item"></span>'
        )
        lang_list += f"""
<li style="animation-delay: {i * delay_between}ms;">
<svg xmlns="http://www.w3.org/2000/svg" class="octicon" style="fill:{color};"
viewBox="0 0 16 16" version="1.1" width="16" height="16"><path
fill-rule="evenodd" d="M8 4a4 4 0 100 8 4 4 0 000-8z"></path></svg>
<span class="lang">{lang}</span>
<span class="percent">{data.get("prop", 0):0.2f}%</span>
</li>

"""

    output = re.sub(r"{{ progress }}", progress, output)
    output = re.sub(r"{{ lang_list }}", lang_list, output)

    generate_output_folder()
    with open("generated/languages.svg", "w") as f:
        f.write(output)
    return sorted_languages


def generate_activity(totals: dict, languages: list) -> None:
    """Render both layouts from the same data as the standalone cards."""
    labels = [
        ("stars", "Stars"),
        ("forks", "Forks"),
        ("contributions", "All-time contributions"),
        ("repos", "Contributed repositories"),
        ("lines_changed", "Lines of code changed"),
        ("views", "Views over 14 days"),
    ]
    rows = []
    for i, (key, label) in enumerate(labels):
        x, y = 20 + 200 * (i % 2), 89 + 57 * (i // 2)
        rows.append(
            f'<text class="number" x="{x}" y="{y}">{totals[key]:,}</text>'
            f'<text class="label" x="{x}" y="{y + 20}">{label}</text>'
        )

    bar, legend = [], []
    start = 20
    for i, (name, data) in enumerate(languages):
        share = data.get("prop", 0)
        color = data.get("color") or "#89958c"
        width = 3.6 * share
        bar.append(
            f'<rect x="{start:.2f}" width="{width:.2f}" y="52" height="8" '
            f'fill="{color}" stroke="var(--paper)"/>'
        )
        start += width
        x, y = 20 + 192 * (i % 2), 89 + 32 * (i // 2)
        fit = ' textLength="100" lengthAdjust="spacingAndGlyphs"' if len(name) > 15 else ""
        legend.append(
            f'<circle cx="{x + 4}" cy="{y - 5}" r="4" fill="{color}"/>'
            f'<text x="{x + 14}" y="{y}"{fit}>{escape(name)}</text>'
            f'<text class="percent" x="{x + 168}" y="{y}">{share:.2f}%</text>'
        )

    with open("templates/activity.svg", encoding="utf-8") as f:
        template = f.read()
    template = template.replace("{{ rows }}", "\n".join(rows))
    template = template.replace("{{ bar }}", "\n    ".join(bar))
    template = template.replace("{{ legend }}", "\n  ".join(legend))
    for suffix, width, height, offset in [
        ("", 816, 242, "416 0"),
        ("-stacked", 400, 500, "0 258"),
    ]:
        svg = template.replace("{{ size }}", f"{width} {height}")
        svg = svg.replace("{{ width }}", str(width)).replace("{{ height }}", str(height))
        with open(f"generated/activity{suffix}.svg", "w", encoding="utf-8") as f:
            f.write(svg.replace("{{ offset }}", offset))


################################################################################
# 主函数
################################################################################

async def main() -> None:
    """
    生成所有统计图表
    """
    access_token = os.getenv("ACCESS_TOKEN")
    if not access_token:
        raise Exception("需要提供 Personal Access Token!")
    user = os.getenv("GITHUB_ACTOR")
    if user is None:
        raise RuntimeError("需要设置环境变量 GITHUB_ACTOR")
    exclude_repos = os.getenv("EXCLUDED")
    excluded_repos = (
        {x.strip() for x in exclude_repos.split(",")} if exclude_repos else None
    )
    exclude_langs = os.getenv("EXCLUDED_LANGS")
    excluded_langs = (
        {x.strip() for x in exclude_langs.split(",")} if exclude_langs else None
    )
    # 将真值转换为布尔值
    raw_ignore_forked_repos = os.getenv("EXCLUDE_FORKED_REPOS")
    ignore_forked_repos = (
        not not raw_ignore_forked_repos
        and raw_ignore_forked_repos.strip().lower() != "false"
    )
    async with aiohttp.ClientSession() as session:
        s = Stats(
            user,
            access_token,
            session,
            exclude_repos=excluded_repos,
            exclude_langs=excluded_langs,
            ignore_forked_repos=ignore_forked_repos,
        )
        # get_stats initializes empty caches before its first network request.
        # Finish populating them before either renderer reads the repository list.
        await s.get_stats()
        languages, totals = await asyncio.gather(
            generate_languages(s), generate_overview(s)
        )
        generate_activity(totals, languages)


if __name__ == "__main__":
    asyncio.run(main())
