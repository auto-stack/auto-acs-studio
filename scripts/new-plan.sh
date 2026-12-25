#!/usr/bin/env bash
# Spark 主检出独占取号。只创建草稿和推进本仓计数器，不暂存或提交。
set -euo pipefail

fail() { echo "new-plan: $*" >&2; exit 1; }
[[ $# == 1 && $1 =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || fail "usage: $0 <kebab-case-slug>"
slug=$1
product=/sys/class/dmi/id/product_name
[[ $OSTYPE == linux* && -r $product && $(<"$product") == NVIDIA_DGX_Spark ]] ||
    fail "仅 NVIDIA DGX Spark 可取号"

cd -P -- "$(dirname -- "$0")/.."
[[ $PWD == "$HOME/autostack/auto-acs-studio" && -d .git && ! -L .git &&
   $(git rev-parse --show-toplevel) == "$PWD" &&
   $(git rev-parse --absolute-git-dir) == "$PWD/.git" &&
   $(git rev-parse --path-format=absolute --git-common-dir) == "$PWD/.git" ]] ||
    fail "请使用 ~/autostack/auto-acs-studio 独立主检出"
case $(git remote get-url origin) in
    git@github.com:auto-stack/auto-acs-studio.git|https://github.com/auto-stack/auto-acs-studio.git) ;;
    *) fail "origin 与 auto-stack/auto-acs-studio 不符" ;;
esac

# 锁定目录而非将被原子替换的计数器。进程退出时内核自动释放锁。
exec 9<.git
flock -x 9
[[ $(git symbolic-ref -q HEAD) == refs/heads/main ]] || fail "只允许在 main 分支取号"
plans=docs/plans
ledger=$plans/.next-id
for dir in docs "$plans" "$plans/archive"; do
    [[ -d $dir && ! -L $dir && -r $dir && -x $dir ]] || fail "目录缺失、不可读或为链接: $dir"
done
[[ -f $ledger && ! -L $ledger ]] || fail "取号簿缺失或为链接"
mapfile -t rows < "$ledger"
[[ ${#rows[@]} == 1 && ${rows[0]} =~ ^([0-9]{3}|[1-9][0-9]{3,8})$ ]] || fail "取号簿格式无效"
id=${rows[0]}

# 逐一核对活动和归档文件，按十进制识别 001 和 1 等相同编号。
shopt -s nullglob
declare -A seen=()
high=0
for path in "$plans"/[0-9]*-*.md "$plans/archive"/[0-9]*-*.md; do
    name=${path##*/}
    number=${name%%-*}
    [[ $number =~ ^[0-9]{1,9}$ ]] || fail "计划文件名无效: $path"
    n=$((10#$number))
    [[ $n -gt 0 && ! -v seen[$n] ]] || fail "编号无效或重复: $path"
    seen[$n]=$path
    [[ ${name#*-} != "$slug.md" ]] || fail "同名计划已存在: $path"
    if (( n > high )); then high=$n; fi
done
(( 10#$id == high + 1 )) || fail "取号簿 $id 与已有最大编号 $high 不一致，请先核对"
file=$plans/$id-$slug.md
[[ ! -e $file && ! -L $file ]] || fail "拒绝覆盖 $file"
today=$(date +%F)
tmp=$(mktemp "$plans/.next-id.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
printf '%03d\n' "$((high + 2))" > "$tmp"
chmod --reference="$ledger" "$tmp"
set -o noclobber
cat > "$file" <<EOF
---
roadmap_id: null
plan_id: PLAN-$id
status: drafting
feature_name: $slug
author: []
created_at: $today
updated_at: $today
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: []
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: []
current_step: 0
total_steps: 0
---

# [PLAN-$id] $slug

## 0. 变更摘要

## 1. 目标

## 2. 架构方案

## 3. 技术栈

## 4. 需求分析与背景调查

## 5. 详细设计

### 规范增量

## 6. 测试设计

## 7. 验收标准

## 8. 执行步骤

## 9. 复审记录

## 10. 待澄清事项
EOF
mv -T -- "$tmp" "$ledger"
trap - EXIT
printf 'created: %s\nnext id: %s\n' "$file" "$(<"$ledger")"
