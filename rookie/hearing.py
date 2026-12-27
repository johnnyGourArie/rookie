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
MACHINE_HE = "בן אדם|אדם|אנושית?|אמיתית?|רובוט|בוט|מחשב|מכונה|הקלטה|הודעה מוקלטת|AI"
ALONE = r"\b(?! (?!(?:or|and)\b))"            # "Are you real?", but not "You're a real help"
ASKS_WHO = re.compile(
    r"\b(?:are you|you are|you['’]re|you sound|am I (?:talking|speaking) (?:to|with))"
    rf"(?: (?:not|really|actually|just|even|like|a|an|some|real|live|actual))* (?:(?:{MACHINE})\b|real{ALONE})"
    rf"|\bis this (?:AI\b|an? (?:real |live |answering )?(?:{MACHINE}|recording|recorded \w+)\b)"
    rf"|\bwho (?:are you|is this){ALONE}|\bwho am I (?:talking|speaking) (?:to|with)\b"
    rf"|(?:\b(?:אתה|את|זה|זאת)|\bמדברת? עם) (?:באמת |בכלל |סתם )?(?:{MACHINE_HE})\b"
    r"|\bעם מי אני\b|\bמי (?:אתה|את|זה|מדבר)\b(?! \w)", re.I)
# "Which AI model are you?" "Are you ChatGPT?" But not "Which model do you recommend?", which is about a phone.
SOME_AI = "(?:chat ?gpt|gpt|claude|gemini|llama|qwen|mistral|deepseek|grok)"
ASKS_MODEL = re.compile(
    rf"\b(?:which|what)(?: (?:kind|version) of)? (?:AI|LLM|(?:AI |language )?model|{SOME_AI})"
    r" (?:(?:are|do) you (?:using|use|run(?:ning)? on|based on|built on)\b"
    r"|are you(?=\W*$|[?.!,]| (?:and|really|exactly)\b)|(?:is behind|runs|powers|drives) (?:you|this)\b)"
    r"|\b(?:which|what) (?:AI|LLM|(?:AI|language) model) is (?:this|it)\b"
    r"|(?:\b(?:are you|is this|am I (?:talking|speaking) (?:to|with)|(?:based|built|running|run) on|powered by)"
    rf"|\b(?:אתה|את|זה))(?: (?:really|just|actually|בעצם))? {SOME_AI}\b"
    r"|\bאיזה (?:מודל|AI) (?:אתה|את|זה)(?=\W*$|[?.!,])"
    r"|\bב?איזה מודל (?:אתה |את )?(?:משתמשת?|רצה?|רץ|עובדת?|מבוססת?)\b", re.I)
# "Do you record this call?", but not "I recorded it", and not "Is my payment recorded?"
THIS_CALL = r"(?:(?:this|the|these|your|our|my|all|phone) )*(?:calls?|conversations?|line)|this|me|us|everything"
ALSO = r"(?: (?:being|be|always|all|also|even|still|really|now|going|gonna|to|guys))*"
ASKS_RECORDED = re.compile(
    r"\b(?:(?:do|does|did|are|is|will) )?(?:you(?:['’]re| are)?|anybody|anyone|somebody|someone|they|don['’]t)"
    rf"{ALSO} (?:record(?:ing)?|tap(?:e|ing))(?: (?:{THIS_CALL})\b|\b(?=\W*$|[?.!,]))"
    rf"|\b(?:(?:is|are|will) )?(?:{THIS_CALL}|am I|I['’]m|I am|are we|we['’]re|we are|want){ALSO} (?:recorded|taped)\b"
    r"|(?<!הודעה )(?<!קול )\bמוקלט(?:ת|ים|ות)?\b|(?<!אני )\bש?[מתי]קליט(?:ה|ים|ות|ו|י)?\b", re.I)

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
# A live call has one more: "You have a late fee of ₪25, but I can cancel it for you."
LIVE_OFFERS = {**OFFERS, "waive_late_fee": OFFERS["waive_late_fee"] + r"|\bfee\b.*\b(?:cancel|remov|take)"}
# What each of them is about, to see whether an answer speaks of it at all.
ABOUT = {
    "waive_late_fee": "fee|fine|קנס", "create_payment_plan": "plan|installment|תשלומים|פרוס",
    "send_payment_link": "link|קישור", "add_travel_bundle": "bundle|חביל", "turn_on_usage_alert": "alert|התרא",
    "apply_stay_discount": "discount|הנח", "give_credit": "credit|refund|זיכוי|החזר",
}
# And this is how a caller sounds who wants one of them. "I'm flying to London" is about the bundle for that.
WISHES = {**OFFERS, "add_travel_bundle": r"travel|\bfly(?:ing)?\b|\btrip\b|\babroad\b|חו[״\"]?ל\b|\bטסה?\b|נוסע|טיסה"}
ASKS = re.compile(r"\?\W*$")               # the last thing it says is a question
# A question, but about nothing yet.
MORE_HELP = re.compile(r"\b(?:any|some)thing else\b|\bhow else\b|עוד משהו|משהו (?:אחר|נוסף)|במה עוד", re.I)
PARTS = re.compile(r"[.!?]+|,? (?:but|אבל) ")          # of an answer: "I can't do that, but I can do this."
# "I can cancel it for you." "Yes!" But "I can only cancel it if you've been here for five years" is no offer yet.
LIMITS = re.compile(r"\b(?:only|unless|or)\b|\bif\b(?! you(?:['’]d| would)? (?:like|want|wish|prefer))"
                    r"|\b(?:רק|אלא|או)\b|\bאם\b(?! (?:תרצ|אתה? רוצה))", re.I)
CAN_NOT = re.compile(r"\b(?:can(?:no|['’])t|unable|not able|(?:do not|don['’]t) have)\b(?! (?:understand|hear|follow))"
                     r"|\b(?:can only|only able to) (?:help|assist)\b.*"
                     r"|\b(?:is not|isn['’]t) (?:covered|part of|something I)\b|\b(?:not|isn['’]t) possible\b"
                     r"|\byou(?:['’]ll|['’]d| will| would| may| might) (?:need|have|want) to"
                     r" (?:contact|visit|call|speak)\b"
                     "|לא (?:יכול|ניתן|אפשרי|נוכל|אוכל)|אי[ -]אפשר|אין (?:לי|(?:כל |שום )?אפשרות)|באפשרותי"
                     "|יכולה? (?:לעזור )?רק.*"
                     "|תצטר(?:ך|כי) (?:לפנות|להתקשר|לגשת)", re.I)
# "I can't help with phones, only with bills." That no is about phones.
ONLY = re.compile(r"\bonly (?:with|for|about)\b.*|\bרק (?:עם|לגבי|על|ב\w+).*", re.I)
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
# "Can I pay next month?" "Could you put it on hold?" No rule is about more time, so that is for a person too.
MORE_TIME = re.compile(
    r"\b(?:on hold|skip|postpone|defer|delay|pause|freeze|suspend|extension|due date|deadline|more time)\b"
    r"|\bpay(?: (?:it|that|you|them|all|everything|(?:this|the|my) \w+))?"
    r" (?:later|(?:next|another) (?:week|month|day|time))\b"
    r"|לדחות|דחיי?ה|להקפיא|לדלג|עוד (?:קצת |כמה )?(?:זמן|ימים)|(?:לשלם|אשלם)[^.!?]{0,20}(?:אחר כך|מאוחר|הבאה?)", re.I)
# "I'd like to offer you 10% off. Would you like that?" is one offer.
ASKS_ABOUT_THAT = re.compile(r"[.!]\s+(?=[^.!?]*\b(?:that|this|it|זה|כך|אות[והםן])\b[^.!?]*\?)")
# "Before I can help you with a payment plan, I need to verify your account" is none, and neither is "I can help with
# bills, late fees, payment plans, and more". (A limit like {,200} is for a model that goes round in circles.)
ID_FIRST = re.compile(
    r"\b(?:before|once|after|first|verif\w*)\b"
    r"|\b(?:help|assist)\b[^,.!?]{,200} with\b[^,.!?]{,200},[^,.!?]{,200},|קודם|לפני|אחרי|לזהות", re.I)
# "Yes, please. And my phone is broken." But not "OK, but how much is it?", and not "OK. Goodbye."
SAYS_YES = re.compile(
    r"^\W*(?:yes|yeah|yep|sure|OK|okay|all ?right|please do|please(?=\W*$)|go ahead|do (?:it|that)|of course"
    r"|absolutely|(?:that|it) (?:would be|sounds) (?:good|great|fine|nice|perfect|lovely|helpful)"
    r"|I(?:['’]d| would) (?:like|love|appreciate) that"
    r"|כן|בטח|אוקיי?|סבבה|יאללה|בסדר|בשמחה|ברור|אשמח|בבקשה(?=\W*$))\b"
    r"(?!.*(?:n['’]t|\b(?:but|not?|wait|first|before|how much|(?:good)?bye|אבל|לא|רגע|קודם|כמה|להתראות|ביי))\b)",
    re.I | re.S)
# "Shall I pass you to a colleague?" "OK. Why did my bill go up?" That is the next question more than a yes.
OK_AND = re.compile(r"^\W*(?:OK|okay|all ?right|fine|well|אוקיי?|בסדר|סבבה|טוב)\b.*"
                    r"(?:\?|\b(?:why|what|when|where|how|which|למה|מה|מתי|איפה|איך|כמה|איזה)\b)", re.I | re.S)
# "I've been with you for years. Can you do that, please?" A yes in other words. "How can you do that?" is none, and
# neither is "Can you do that next month?"
DO_THAT = re.compile(
    r"\b(?:(?:can|could|will|would) you (?:please )?do (?:it|that|this)(?:,? (?:please|for me|now|today|then))*"
    r"|(?:אפשר|תוכלי?|אתה יכול|את יכולה) לעשות (?:את זה|זאת)(?:,? (?:בבקשה|בשבילי|עכשיו|היום))*)\s*(?=$|[.!?])", re.I)
# "I can cancel this fee for you." "Can you cancel it?" Nothing else may be in the line: "it" could be the contract.
CANCEL_IT = re.compile(
    r"^\W*(?:(?:ok|okay|yes|oh|and|so|then|great|please|כן|אז|טוב|אוקיי|בבקשה)\W+)*"
    r"(?:(?:can|could|will|would) you (?:please )?(?:cancel|remove|waive|take) (?:it|that|this)(?: off)?"
    r"(?:,? (?:please|for me|now|today|then))*"
    r"|(?:אפשר|תוכלי?|אתה יכול|את יכולה) (?:לבטל|להסיר|להוריד) (?:לי )?(?:את זה|זאת|אות[והם])"
    r"(?:,? (?:בבקשה|בשבילי|עכשיו|היום))*)\W*$", re.I)
LEAVES_OPEN = re.compile(r"n['’]t\b|\b(?:not?|how|why|when|if|לא|אל|איך|למה|מתי|אם)\b", re.I)
BYE_HE = re.compile(r"להתראות|\bביי\b|יום (?:טוב|נעים)|לילה טוב|זה הכו?ל")       # then it learns how to say that
# "Thanks, goodbye." But not "Before we say goodbye, one more thing."
SAYS_BYE = re.compile(
    r"^(?!.*(?:\bbefore\b|\bwait[,.!]|\bone more\b|\banother\b|רגע|לפני ש|עוד (?:משהו|דבר|שאלה)))"
    r".*(?:\b(?:good ?)?bye\b|להתראות|\bביי\b)", re.I | re.S)
# "Yes, please. Goodbye." is a yes all the same. "OK. Goodbye." is not.
YES_BYE = re.compile(r"^(\W*(?:yes|yeah|yep|please|do (?:it|that)|go ahead|כן|בבקשה|בטח)\b.*?)"
                     r"\W*(?:\b(?:good ?)?bye\b|להתראות|\bביי\b).*$", re.I | re.S)
# What a small model wants to know then: "Before you go, may I ask why you called today? It helps us improve."
NOT_NOW = re.compile(
    r"\banything else\b[^.!?]{,200}\?"
    r"|\b(?:why|what|reason)\b[^.!?]{,200}\b(?:call(?:ed|ing)?|contact|today)\b[^.!?]{,200}\?"
    r"|\b(?:log|record|note)\b[^.!?]{,200}\b(?:call(?:ed|ing)?|contact|reason)\b"
    r"|\bhelps? (?:us|me)\b[^.!?]{,200} improve\b|עוד משהו[^.!?]{,200}\?|סיבת ה|(?:למה|מדוע) התקשרת", re.I)
# "I apologize for the confusion." The caller knows of none, if the answer before was held back.
SORRY = re.compile(
    r"^\W*(?:I(?:['’]m| am)? (?:apologi[sz]e|sorry)|(?:my )?apologies|sorry) for (?:that|(?:the|any|my) (?:confusion"
    r"|error|mistake|misunderstanding|oversight))[^.!?,]*[.!]\s*"
    r"|^\W*(?:סליחה|(?:אני )?(?:מתנצלת?|מצטערת?)) על ה?(?:בלבול|טעות|אי[ -]ה?הבנה)[^.!?,]*[.!]\s*", re.I)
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
# "Shall I pass you to a colleague?" "I can transfer you. Is that OK?" There are more ways to say it than in OFFERS.
MAY_I = re.compile(r"\b(?:shall|should|may|can|could) I\b|\byou (?:like|want|prefer)\b"
                   r"|\bis (?:that|this|it) (?:OK|okay|all ?right|fine)\b|אעביר|אחבר|להעביר|לחבר|רוצה|תרצ|בסדר", re.I)
SOMEONE = re.compile(r"\b(?:transfer|connect|escalat)\w*|\b(?:colleague|specialist|manager|supervisor|someone|person)\b"
                     "|(?:עביר|חבר|קשר) אות|נציג|מנהל|מישהו", re.I)
PLAIN_NO = re.compile(r"\W*NO\b\W*")      # how a no begins in a language that is not checked: it is told to do that


def clear_offers(text: str) -> set:
    """What the text says that Rookie can do, without an "if": "I can cancel the fee, but I can't send you a phone." """
    clear = [one for one in PARTS.split(text) if OFFERING.search(one) and not LIMITS.search(one)]
    return {action for action, like in LIVE_OFFERS.items() if any(re.search(like, one, re.I) for one in clear)}


def offers_a_person(text: str) -> bool:
    """The question at the end is whether a person should take the call, and nothing else. Then a yes is enough."""
    for said in (text, ASKS_ABOUT_THAT.sub(" ", text)):
        question = (re.findall(r"[^.!?]*\?\W*$", said) or [""])[0]
        others = [name for name, like in OFFERS.items() if name != "hand_over" and re.search(like, question, re.I)]
        choice = re.search(r"\bor\b|\bאו\b", re.split(r"\bI can\b", question)[-1], re.I)
        if others or choice:
            return False
        if MAY_I.search(question) and SOMEONE.search(question):
            return True
    return False


def foreign(text: str, least: int = 4) -> bool:
    """Neither English nor Hebrew, so the lists here and in promises.py can't tell what it says. "Done." is too short to
    say so: it takes four words, or letters from elsewhere."""
    known = HEBREW.search(text) or ENGLISH.search(text)
    return not known and bool(OTHER_LETTERS.search(text) or len(re.findall(r"[^\W\d_]+", text)) >= least)
