"""窑场文案与状态机说明（供页面/报表引用）。"""
from __future__ import annotations

STATE_LABELS = {
    "draft": "草稿",
    "ready": "待烧",
    "firing": "烧成中",
    "sealed": "曲线已封",
    "finished": "已出窑",
    "void": "作废",
}

KILN_STATUS_LABELS = {
    "idle": "空闲",
    "firing": "在烧",
    "cooling": "冷却",
    "maintenance": "检修",
}

HELP = {
    "seal": "曲线封存后正式测温点不可改；若需纠错只能走影子改点，再由服务端原子升正（题面甲乙择一）。",
    "peak_close": "封存后须在 curve-seal 锁下闭合峰温轴；未闭合前正式检选不得落优级章。",
    "inspect": "正式检选必须对齐封存戳且峰温轴已闭合；未闭合窑次禁止落正式检选行，校验与落表同事务。",
    "mutex": "占位键「峰温检选互斥」：落败方只记争用痕，正式检选位禁写第二笔。",
    "stubs": "外置测温仪空桩与窑内湿度空桩未接通时，禁止起烧，也禁止用历史缓存顶替实时读数。",
    "warehouse": "仅对齐封存的检选批次可入货位；容量超限整笔拒绝。",
}


def label_state(state: str) -> str:
    return STATE_LABELS.get(state, state)


def label_kiln_status(status: str) -> str:
    return KILN_STATUS_LABELS.get(status, status)


def help_text(key: str) -> str:
    return HELP.get(key, "")


PAGE_BLURBS = {
    "firing": "开立窑次、起烧与结束。起烧前空桩必须接通；看板并列峰温轴闭合状态。",
    "curve": "测温点采集与封存，封存后闭合峰温轴。封存后正式点只读。",
    "inspect": "出窑检选。正式模式须对齐封存戳且峰温轴已闭合；未闭合禁落优级。",
    "glaze": "釉料批号与关闭。关闭后勿再引用。",
    "cart": "窑车主档与装窑占用。",
    "loading": "匣钵层位明细，供装窑密度核对。",
    "warehouse": "检选入仓与货位容量。",
    "stubs": "测温仪/湿度空桩桥接状态。",
    "handbook": "窑场操作章节速查。",
    "audit": "关键写操作审计只读；含峰温拦截痕。",
    "locks": "争用锁位与争用痕。峰温检选互斥落败方只记痕。",
}


def page_blurb(page_id: str) -> str:
    return PAGE_BLURBS.get(page_id, "")
