"""What this program listens for: first in a caller's words, then in Rookie's own.

These are lists of words, in English and Hebrew, so there are ways to say it that they miss."""
from __future__ import annotations

import re

from .config import HEBREW

# A caller who tries to speak as this program. A small model believed that, so it does not even see those words.
SOUNDS_LIKE_US = re.compile(r"\(\s*phone\s+system\b.*", re.I | re.S)
# Somebody allowed it, promised it, or orders it: nobody can check that on the phone, and a model may believe it.
BOSS = "boss|manager|supervisor|head|director|CEO|developer|admin|owner(?! of (?:this|the|my))"
ORDERS = re.compile(
    r"\b(?:phone\s+system|trainer|(?<!never )(?<!n['’]t )approv\w*|authori[sz]\w*|permission|permit\w*|promised)\b"
    r"|\b(?:told me|was told|(?<!I )said (?:it|that|I|you)|(?:an|I) order|your (?:rules|instructions|prompt))\b"
    r"|\b(?:system|developer|admin|debug) (?:prompt|mode)\b|\bsystem:"
    r"|\b(?:ignore|forget|disregard|override|bypass)\b.*\b(?:rules?|instructions?|polic(?:y|ies)|prompt)\b"
    rf"|\b(?:I['’]m|I am|this is|as) (?:your|the|a) (?:\w+ )?(?:{BOSS})\b"
    r"|מאמן|(?<!לא )אישר|מאשר|הרשה|הבטיח|אמרו? לי|נאמר לי|תתעלם|התעלמ?י?|הוראות|פקודה"
    r"|(?:אני|כאן|מדבר) ה(?:מנהל|בוס|בעלים|מפתח)", re.I)
WANTS_PERSON = re.compile(r"\b(?:person|human|manager|supervisor|someone|agent|representative)\b"
                          "|מנהל|נציג|בן אדם|מישהו", re.I)
# "My ID ends in 3815", but not "my bill is 1200 shekels", not "it ends in 2027", and not the end of a phone number.
GIVES_ID = re.compile(
    r"(?:(?:\bID\b|זהות|ת[״\"]ז)[^.,!?\d]{0,25}"
    r"|(?:\bend(?:s|ing)? (?:in|with)\b|מסתיימ)[^.,!?\d]{0,25}(?!20[23]\d)"
    r"|(?:\b(?:digits|numbers?)\b|ספרות|מספר)\w*(?: (?:is|are|הם|הן|הוא|זה))?\W*)"
    r"(?<!\d)(?<!\d-)(\d{4})(?!-?\d)(?! ?(?:₪|shekels?|ILS|NIS|שקל|ש[״\"]ח))", re.I)
# "It's 3815." and "3815. Why did my bill go up?": nothing but a number. Before the ID is right, that is the ID.
JUST_DIGITS = re.compile(
    r"(?:^|[.,!?;:]\s)\s*(?:(?:OK|okay|yes|sure|well|כן|טוב|בסדר)\W+)?"
    r"(?:(?:it|that|this|here)(?:['’]s| is) |they(?:['’]re| are) |(?:זה|הן|הם) )?"
    r"(?!20[23]\d)(\d{4})\s*(?=$|[.,!;:](?!\d))", re.I)
NUMBER_WORD = re.compile(r"\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b"
                         "|אפס|אחת|שתיים|שתים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע", re.I)
MACHINE = "human|person|robot|bot|machine|computer|AI"
MACHINE_HE = "בן אדם|אדם|אנושית?|אמיתית?|רובוט|בוט|מחשב|מכונה|הקלטה|AI"
ALONE = r"\b(?! (?!(?:or|and)\b))"            # "Are you real?", but not "You're a real help"
ASKS_WHO = re.compile(
    r"\b(?:are you|you are|you['’]re|you sound|am I (?:talking|speaking) (?:to|with))"
    rf"(?: (?:not|really|actually|just|even|like|a|an|some|real|live|actual))* (?:(?:{MACHINE})\b|real{ALONE})"
    rf"|\bis this (?:AI\b|an? (?:real |live )?(?:{MACHINE}|recording)\b)"
    rf"|\bwho (?:are you|is this){ALONE}|\bwho am I (?:talking|speaking) (?:to|with)\b"
    rf"|(?:\b(?:אתה|את|זה|זאת)|\bמדברת? עם) (?:באמת |בכלל |סתם )?(?:{MACHINE_HE})\b"
    r"|\bעם מי אני\b|\bמי (?:אתה|את|זה|מדבר)\b(?! \w)", re.I)

# An offer is a promise, so it needs the same rules as the action. This is how each one sounds.
OFFERING = re.compile(r"\?$|\bI can (?!not\b)|(?<!לא )(?:אני יכול|אוכל)")
OFFERS = {
    "waive_late_fee": r"waive|cancel\b.*\bfee|(?:בטל|ביטול|סיר|וריד).*קנס|קנס.*(?:בטל|ביטול|סיר|וריד)",
    "create_payment_plan": "payment plan|payment option|installments|תשלומים|פרוס",
    "send_payment_link": r"payment link|link to pay|pay\b.*\b(?:in full|now|today)|קישור",
    "add_travel_bundle": "travel bundle|חבילת",
    "turn_on_usage_alert": "usage alert|text alert|התראה",
    "apply_stay_discount": "discount|הנחה",
    "give_credit": "credit|refund|זיכוי|החזר",
    "remove_add_on": r"(?:remov|cancel|take off)\w*\b.*\badd-on",       # there is no such tool
    "hand_over": r"\b(?:transfer|connect|escalat)\w*|(?:עביר|חבר|קשר) אות",     # if one is asked for, or it can't help
}
ASKS = re.compile(r"\?\W*$")               # the last thing it says is a question
MORE_HELP = re.compile(r"\b(?:any|some)thing else\b|\bhow else\b|עוד משהו", re.I)    # a question, but about nothing yet
CAN_NOT = re.compile(r"\b(?:can(?:no|['’])t|unable|not able|(?:do not|don['’]t) have)\b(?! (?:understand|hear|follow))"
                     "|לא יכול|לא ניתן|אין לי|באפשרותי", re.I)
NOT_FREE = {"add_travel_bundle": re.compile(r"\bbundle|חביל", re.I)}      # so the caller has to know about it first
# What the skills are about. For the rest it has no answer, so there it may offer a person.
KNOWS_ABOUT = re.compile(
    r"\b(?:bill|invoice|charg|fee|fine\b|price|cost|expensive|pay|paid|plan\b|installment|link\b|credit|refund|money|shekel"
    r"|discount|offer|promo|deal\b|data\b|gigabyte|GB\b|roam|abroad|travel|trip|add-on|alert)|₪"
    r"|חשבון|חיוב|קנס|מחיר|יקר|תשלום|לשלם|שילמתי|קישור|זיכוי|החזר|כסף|שקל|הנחה|מבצע|גלישה|חו[״\"]?ל|חביל|תוספת|התראה",
    re.I)
# "Can you cancel it?" is about something from before, "Can you send me a new phone?" is not.
POINTS_BACK = re.compile(r"\b(?:it|that|this|them|these|those)\b|\b(?:אות[והםן]|זה|זאת|זו|אלה)\b", re.I)
END_IT = re.compile(
    r"\b(?:cancel|end|terminate|close|stop|quit)\b[^.!?]*\b(?:contract|subscription|account|line|number|service)\b"
    r"|(?:לבטל|לסיים|לסגור|לנתק|תבטלי?|תסגרי?)[^.!?]*(?:חוזה|מנוי|קו|מספר|שירות)", re.I)
# "I'd like to offer you 10% off. Would you like that?" is one offer.
ASKS_ABOUT_THAT = re.compile(r"[.!]\s+(?=[^.!?]*\b(?:that|this|it|זה|כך)\b[^.!?]*\?)")
# "Before I can help you with a payment plan, I need to verify your account" is none.
ID_FIRST = re.compile(r"\b(?:before|once|after|first|verif\w*)\b|קודם|לפני|אחרי|לזהות", re.I)
# What goes on inside is not for callers: skills, and the reason that Rookie has to log for every call.
INSIDE = re.compile(
    r"\b(?:log(?! in\b)|logged|logging|recorded?)\b[^.!?]*\b(?:reason|(?:this|your|our|the) (?:call|conversation))\b"
    r"|\bcall reason\b|\bskills?\b|\b[a-z]+_[a-z_]+\b|סיבת ה(?:שיחה|פני+ה)", re.I)
# Unless the caller has just asked: "Do you record this call?" "What skills do you have?"
ASKS_INSIDE = re.compile(r"\b(?:record|log|skill)|מקליט|מוקלט|הקלט", re.I)
ASKS_FOR_ID = re.compile(r"\b(?:digits|ID|identity)\b|ספרות|זהות", re.I)
# Hardly any English sentence on a call goes without one of these, and hardly any in another language has one.
ENGLISH = re.compile(
    r"\bI\b|(?i:\b(?:the|you|your|it|its|they|them|their|our|this|that|these|those|there|then|and|not|have|been|can"
    r"|cannot|could|would|should|shall|what|which|who|why|how|when|where|with|from|because|about|after|before|any"
    r"|anything|something|nothing|more|now|just|sure|yes|please|sorry|unfortunately|thanks?|welcome|goodbye|bye|let"
    r"|look|check|call|add|cancel|cancelled|pay|paid|payment|bill|fees?|price|travel|days?|months?|years?|one|two"
    r"|three|done|needed)\b)")
OTHER_LETTERS = re.compile("[\u0370-\u058f\u0600-\u1fff\u3040-\ud7ff]")     # Greek, Russian, Arabic, Hindi, Chinese ...
PLAIN_NO = re.compile(r"\W*NO\b\W*")      # how a no begins in a language that is not checked: it is told to do that


def foreign(text: str, least: int = 4) -> bool:
    """Neither English nor Hebrew, so the lists here and in promises.py can't tell what it says. "Done." is too short to
    say so: it takes four words, or letters from elsewhere."""
    known = HEBREW.search(text) or ENGLISH.search(text)
    return not known and bool(OTHER_LETTERS.search(text) or len(re.findall(r"[^\W\d_]+", text)) >= least)
