"""Detect likely price class (free / iap / paid) from public README or description text.

Conservative: negations ("no in-app purchases") are honoured, and plain donation links
are never treated as a purchase. Returns '' when the text gives no usable signal.
"""
import re

_NEG=r'(?:no|not|without|zero|free\s+of|never|لا|بدون)\s+(?:\w+\s+){0,2}?'
_IAP=re.compile(r'(?i)\b(?:in[- ]?app\s+(?:purchases?|billing|products?|subscriptions?)|pro\s+(?:version|features?|edition|unlock)|premium\s+(?:features?|version|edition|unlock|subscription|plan)|unlock\s+(?:pro|premium|all|the\s+full)|upgrade\s+to\s+(?:pro|premium)|subscriptions?\s+(?:plan|required|model)|lifetime\s+(?:license|purchase|unlock)|freemium)\b|مشتريات\s+داخل')
_PAID=re.compile(r'(?i)\b(?:paid\s+(?:app|application|only|version)|one[- ]time\s+(?:purchase|payment|fee)|(?:purchase|buy)\s+(?:a\s+|the\s+)?(?:license|licence)|(?:buy|purchase)\s+(?:it\s+|the\s+app\s+)?(?:on|from|at|via)\s+(?:the\s+)?(?:google\s+play|play\s+store|gumroad|patreon)|requires?\s+(?:a\s+)?(?:paid|purchase|license|licence)|price\s*[:=]?\s*[$€£]\s*\d)')
_FREE=re.compile(r'(?i)\b(?:100\s*%\s+free|completely\s+free|totally\s+free|free\s+and\s+open[- ]source|free\s+(?:software|forever)|free\s+of\s+charge)\b')
_PAYMENT_NEG=re.compile(r'(?i)\b(?:no|without|zero|free\s+of)\s+(?:\w+\s+){0,3}(?:in[- ]?app\s+(?:purchases?|billing)|premium|paywall|subscriptions?|ads)\b')


def _clean(text):
    text=re.sub(r'<!--.*?-->',' ',text,flags=re.S)
    text=re.sub(r'(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*','',text)
    return re.sub(r'!?\[([^\]]*)\]\([^)]*\)',r'\1',text)


def _hits(rx,text):
    n=0
    for m in rx.finditer(text):
        before=text[max(0,m.start()-40):m.start()]
        if re.search(_NEG+r'$',before,re.I):
            continue
        n+=1
    return n


def detect(*texts):
    text=_clean('\n'.join(t for t in texts if isinstance(t,str))[:150000])
    if not text.strip():
        return ''
    paid=_hits(_PAID,text)
    iap=_hits(_IAP,text)
    if paid and paid>=iap:
        return 'paid'
    if iap:
        return 'iap'
    if _FREE.search(text) or _PAYMENT_NEG.search(text):
        return 'free'
    return ''
