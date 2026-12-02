"""Plain-language notice to the claimant, in English, Spanish or Chinese.

Written from fixed templates, never by the AI: every sentence is reviewed text, and the only case-specific
parts are names, dates and provider names taken from the claim folder. It is issued only after an examiner
has signed the screening decision. It never says "denied": the screening step cannot deny a claim.
"""
from __future__ import annotations

from datetime import date

LANGS = {"en": "English", "es": "Español", "zh": "中文"}

T = {
    "en": dict(
        head="Update on your disability claim",
        to="To", filed="Claim filed", ref="Claim reference",
        ft_title="Your claim has been selected for faster review",
        ft_body=("A disability examiner reviewed the medical records we received about your claim and selected it "
                 "for faster review. You do not need to do anything now. This is not yet the final decision: we will "
                 "send you a separate letter with the decision."),
        hq_title="Your claim is being reviewed in the usual way",
        hq_body=("A disability examiner will review your claim in full. This is not a denial, and it does not mean "
                 "anything is wrong with your claim. Most claims are reviewed this way. We may contact you or your "
                 "doctors for more information."),
        have="Medical records we have received", none_yet="None yet.",
        wait="Records we asked for and have not received yet",
        wait_help=("If you can, ask these offices to answer our request. You do not need to collect records "
                   "yourself; we request them directly from your doctors and hospitals."),
        own="Documents you gave us",
        own_help=("Thank you. We review everything you send. To use a medical record for a decision, we confirm "
                  "it with the doctor or hospital that wrote it."),
        next="What happens next",
        next_ft="We expect to decide your claim sooner than usual. We will write to you with the decision.",
        next_hq=("Tell us if you see a new doctor, go to a hospital, or if your condition changes. "
                 "Keep your appointments; they help us decide your claim."),
        help="Questions? Call Social Security at 1-800-772-1213 (TTY 1-800-325-0778). We provide an interpreter free of charge.",
        draft="Draft: issued only after an examiner signs the screening decision.",
        proto="PROTOTYPE - simulated claim, not an official notice.",
        recd="received"),
    "es": dict(
        head="Información sobre su solicitud de beneficios por incapacidad",
        to="Para", filed="Fecha de la solicitud", ref="Referencia de la solicitud",
        ft_title="Su solicitud fue seleccionada para una revisión más rápida",
        ft_body=("Un examinador de incapacidad revisó los expedientes médicos que recibimos sobre su solicitud y la "
                 "seleccionó para una revisión más rápida. No necesita hacer nada por ahora. Esta todavía no es la "
                 "decisión final: le enviaremos otra carta con la decisión."),
        hq_title="Su solicitud se está revisando de la manera habitual",
        hq_body=("Un examinador de incapacidad revisará su solicitud por completo. Esto no es una denegación y no "
                 "significa que haya un problema con su solicitud. La mayoría de las solicitudes se revisan así. "
                 "Es posible que nos comuniquemos con usted o con sus médicos para pedir más información."),
        have="Expedientes médicos que hemos recibido", none_yet="Ninguno todavía.",
        wait="Expedientes que pedimos y todavía no hemos recibido",
        wait_help=("Si puede, pida a estas oficinas que respondan a nuestra solicitud. Usted no necesita reunir los "
                   "expedientes; nosotros los pedimos directamente a sus médicos y hospitales."),
        own="Documentos que usted nos entregó",
        own_help=("Gracias. Revisamos todo lo que nos envía. Para usar un expediente médico en una decisión, lo "
                  "confirmamos con el médico o el hospital que lo escribió."),
        next="Próximos pasos",
        next_ft="Esperamos decidir su solicitud antes de lo habitual. Le escribiremos con la decisión.",
        next_hq=("Avísenos si consulta a un nuevo médico, si va a un hospital o si su condición cambia. "
                 "Asista a sus citas; nos ayudan a decidir su solicitud."),
        help=("¿Preguntas? Llame al Seguro Social al 1-800-772-1213 (TTY 1-800-325-0778). Le ofrecemos un "
              "intérprete gratis."),
        draft="Borrador: se envía solo después de que un examinador firme la decisión de evaluación.",
        proto="PROTOTIPO - solicitud simulada, no es un aviso oficial.",
        recd="recibido"),
    "zh": dict(
        head="关于您的残障福利申请的最新情况",
        to="致", filed="申请日期", ref="申请编号",
        ft_title="您的申请已被选入快速审核",
        ft_body=("一位残障审核员审阅了我们收到的与您申请相关的病历，并将您的申请选入快速审核。您现在无需做任何事情。"
                 "这还不是最终决定：我们会另行寄信告知您决定结果。"),
        hq_title="您的申请正在按常规流程审核",
        hq_body=("一位残障审核员将对您的申请进行全面审核。这不是拒绝，也不代表您的申请有任何问题。大多数申请都按这种方式审核。"
                 "我们可能会联系您或您的医生，以获取更多信息。"),
        have="我们已收到的病历", none_yet="暂无。",
        wait="我们已申请但尚未收到的病历",
        wait_help="如果可以，请请求这些机构回复我们的调取请求。您无需自行收集病历；我们会直接向您的医生和医院调取。",
        own="您提交给我们的文件",
        own_help="谢谢。我们会审阅您提交的所有材料。若要将某份病历用于决定，我们会向出具该病历的医生或医院核实。",
        next="接下来会怎样",
        next_ft="我们预计会比通常更早对您的申请作出决定，届时会写信通知您。",
        next_hq="如果您看了新的医生、去了医院，或病情有变化，请告诉我们。请按时就诊，这有助于我们对您的申请作出决定。",
        help="如有疑问，请致电社会保障局 1-800-772-1213（TTY 1-800-325-0778）。我们免费提供口译服务。",
        draft="草稿：仅在审核员签署筛查决定后发出。",
        proto="原型 - 模拟申请，并非正式通知。",
        recd="收到"),
}


def _fmt(d: str, lang: str) -> str:
    try:
        x = date.fromisoformat(d[:10])
    except (TypeError, ValueError):
        return d or ""
    if lang == "zh":
        return f"{x.year}年{x.month}月{x.day}日"
    if lang == "es":
        return f"{x.day:02d}/{x.month:02d}/{x.year}"
    return f"{x:%m/%d/%Y}"


def build(case, screen, received: dict, decision: str | None, lang: str = "en") -> dict:
    """decision: 'fast_track', 'regular_review', or None (not signed yet: the notice is a draft)."""
    t = T.get(lang, T["en"])
    ft = decision == "fast_track"
    have = []
    own = []
    for d in case.documents:
        if d.source_type not in {"ams_record", "ce_report", "third_party"}:
            continue
        when = received.get(d.doc_id) or d.doc_date
        label = f"{d.provider or d.title}" + (f" ({t['recd']} {_fmt(when, lang)})" if when else "")
        (own if d.received_via == "claimant" else have).append(label)
    wait = list(screen.unanswered) if screen else []
    return dict(
        lang=lang, t=t, draft=decision is None, fast_track=ft,
        claimant=case.title, filed=_fmt(case.filing_date, lang), ref=case.case_id,
        title=t["ft_title"] if ft else t["hq_title"], body=t["ft_body"] if ft else t["hq_body"],
        have=have, own=own, wait=wait, next=t["next_ft"] if ft else t["next_hq"])


def to_markdown(n: dict) -> str:
    t = n["t"]
    out = [f"**{t['head']}**", "", f"{t['to']}: {n['claimant']}  ", f"{t['filed']}: {n['filed']}  ",
           f"{t['ref']}: {n['ref']}", "", f"### {n['title']}", n["body"], "", f"**{t['have']}**"]
    out += [f"- {h}" for h in n["have"]] or [t["none_yet"]]
    if n["wait"]:
        out += ["", f"**{t['wait']}**"] + [f"- {w}" for w in n["wait"]] + [t["wait_help"]]
    if n["own"]:
        out += ["", f"**{t['own']}**"] + [f"- {o}" for o in n["own"]] + [t["own_help"]]
    out += ["", f"**{t['next']}**", n["next"], "", t["help"], "", f"_{t['proto']}_"]
    if n["draft"]:
        out.insert(0, f"> {t['draft']}\n")
    return "\n".join(out)
