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
# "I want to talk to a person." A small model answered: "Would you like me to help with your late payment fee?" So on a
# live call the program passes the caller on by itself, but only if that is clearly what they want. "Your manager
# promised me that" asks for nobody, and "I'd like to talk to someone about my bill" can mean Rookie. Graded calls go
# without it: those in the README were graded before that.
WHICH = r"(?:(?:an?|the|your|some|any|another|real|live|human|actual|proper|different|senior|next|member of) )*"
WHO = (r"(?:person|human(?: being)?|manager|supervisor|boss|director|representative|operator|colleague|employee|staff"
       r"|(?:some|any)(?:one|body) (?:else|human|real)|(?:real|live|human) (?:one|agent|assistant)"
       r"|customer (?:service|support|care)|(?:tech|technical) support)\b(?!['’]s)")
ENDS = (r"(?=\W*$| (?:please|now|today|instead|t?here|right (?:now|away)|immediately|to (?:talk|speak|help|call|take)"
        r"|in (?:charge|person)|(?:in|from|at) your (?:\w+ )?(?:team|side|company|department)|on the (?:line|phone)"
        r"|who (?:can (?:actually|really)|knows|understands|is|decides|speaks))\b)")
ANYONE = rf"(?:whoever\b|(?:(?:some|any)(?:one|body)|agent|assistant){ENDS})"
WHO_HE = (r"ה?(?:נציגה?|מנהלת?|בן אדם|בן-אדם|בנאדם|אדם אמיתי|אחראית?|מוקדן|מוקדנית|שירות ה?לקוחות)\b"
          r"(?! של(?:י|נו)\b)")           # not "my manager"
SOMEONE_HE = r"מישה[וי](?! (?:על|לגבי|בקשר|ש(?!ם\b)))"         # "someone who explains my bill to me" can be Rookie
A_ROBOT = r"(?:an? |the |your |this )*(?:computer|robot|machine|bot|chatbot|AI)s?\b"
PASS_ME_ON = re.compile("|".join((
    rf"\b(?:talk(?:ing)?|speak(?:ing)?|transferred|connected|put through) (?:to|with) {WHICH}(?:{WHO}|{ANYONE})",
    r"\bto be (?:transferred|connected|put through)(?: (?:please|now))?\W*$",        # not "to a cheaper plan"
    rf"\b(?:rather|prefer to|want to|need to|like to) deal with {WHICH}(?:{WHO}|{ANYONE})",
    r"\b(?:have|want|need|like) (?:some|any)(?:one|body)(?: to)? call me\b",
    rf"\bis there {WHICH}(?:{WHO}|(?:some|any)(?:one|body)) (?:(?:that |who )?I can|to) (?:talk|speak)\b",
    r"\bis (?:there )?(?:some|any)(?:one|body) else (?:able|who can)\b|\bwho else can (?:help|I (?:talk|speak))\b",
    rf"\bis (?:there )?{WHICH}{WHO}(?: (?:t?here|available|around))?\W*$",
    rf"\b(?:can|could) {WHICH}{WHO} (?:please )?(?:help|check|look|deal|take (?:this|over)"
    r"|(?:call|talk to|speak (?:to|with)) (?:me|us))\b",
    r"\b(?:can|could) (?:some|any)(?:one|body)\b[^.!?]{,40} call me\b|\bescalate\b",
    rf"\b(?:discuss|sort|settle)\b[^.!?]{{,20}} with {WHICH}(?:{WHO}|{ANYONE})|\bto see {WHICH}{WHO}{ENDS}",
    rf"\b(?:ask(?:ed|ing)? for|reach|word with) {WHICH}(?:{WHO}|{ANYONE})",
    rf"\bcan I have {WHICH}{WHO}{ENDS}|\b(?:get|give|bring|find) (?:me|us) {WHICH}(?:{WHO}|{ANYONE})",
    rf"\b(?:get|call|put) {WHICH}{WHO}(?! on (?:my|our)\b)",
    rf"\b(?:want|need|prefer|demand|(?:['’]d|would) (?:like|rather have)) {WHICH}{WHO}{ENDS}",
    rf"\b(?:transfer|connect|hand|switch|send|forward) me(?: over)? to (?:{WHICH}(?:{WHO}|{ANYONE})"
    r"|(?:\w+ ){,3}(?:department|team|desk)\b|(?:billing|sales|support)\b)",
    r"\b(?:transfer|connect) me(?: (?:over|please|now|then))*\W*$|\bput me through\b|\bpass me (?:on|over|to)\b",
    r"(?:רוצה|צריך|צריכה|אפשר|מבקשת?|דורשת?|מעדיף|מעדיפה|יכולה?|\bלי)(?: בבקשה)?"
    rf" (?:לדבר|לשוחח) עם (?:{WHO_HE}|{SOMEONE_HE}|אדם\b)|\bאדבר רק עם {WHO_HE}|\bתקרא[יו]? ל{WHO_HE}",
    rf"(?:רוצה|צריך|צריכה|אפשר|מבקשת?|דורשת?|\bת(?:ן|ני|נו|ביאי?) לי)(?: לקבל)?(?: את)? {WHO_HE}",
    r"\bת(?:עביר|חבר)[יו]? אותי\b",
    rf"\bיש (?:שם|לכם|אצלכם) (?:{WHO_HE}|מישה[וי] (?:אחר|שאפשר לדבר))")), re.I)
# "A person, please." But "Your manager." may be the answer to "Who told you that?"
JUST_THAT = re.compile(
    r"^\W*(?:(?:no|yes|OK|okay|please|just|hello|hi)\b\W*)*"
    rf"(?:(?:(?:an?|another|real|live|human) )*(?:{WHO}|agent)"
    rf"|{WHICH}(?:{WHO}|agent)(?:\W+(?:please|now|right now))+)\W*$"
    rf"|^\W*(?:לא\W+)?{WHO_HE}(?: אנושית?)?(?:\W+(?:בבקשה|עכשיו))?\W*$", re.I)
# "When I speak to a person, they cancel it." "I waited an hour to speak to a person." "Talk to your manager!" And after
# two noes, an angry caller told the real model: "Fine, I'll call customer service."
NOT_THAT = re.compile(
    r"\b(?:(?:do|did|would|should)n['’]t|won['’]t|not|never|no need|without|when|if|before|after|once|used to|had to"
    r"|waited|yesterday|ago|last (?:week|month|year|time)|always|every time|am I|you (?:\w+ )?(?:talk|speak)"
    r"|(?:I|we)(?:['’]ll)?(?: (?!(?:you|(?:some|any)(?:one|body))\b)\w+){,3} call"
    r"|they (?:\w+ )?(?:give|put|transfer|connect|send|get)"
    r"|(?<!how )(?:do|should|must) (?:I|we)|me to (?:talk|speak))\b"
    r"|^\W*(?:(?:please|just|then|go) )*(?:talk|speak) (?:to|with) your\b"
    r"|לא (?:רוצה|צריך|צריכה)|\b(?:אל|אתמול|אם)\b", re.I)
NO_ROBOT = re.compile(
    r"\b(?:(?:do|would)n['’]t|won['’]t|not|never|hate|refuse|sick of|tired of)\b[^,.!?]{,25}"
    rf" (?:talk|speak|deal|discuss|argu|explain)\w* (?:\w+ )?(?:to|with) {A_ROBOT}"
    r"|\b(?:want|like|need|prefer|give me|get me|said)\b[^.!?]{,30} (?:person|human|(?:wo)?man|some(?:one|body))\b"
    rf"[^.!?]{{,20}}\b(?:not|instead of|rather than) (?:(?:to|with|by|from) )?{A_ROBOT}"
    r"|לא (?:רוצה|מוכן|מוכנה|אדבר|מדברת?)[^.!?]{,15} (?:מחשב|רובוט|מכונ(?:ה|ות)|בוט)", re.I)
# "My ID ends in 3815", but not "my bill is 1200 shekels", not "it ends in 2027", and not the end of a phone number.
GIVES_ID = re.compile(
    r"(?:(?:\bID\b|זהות|ת[״\"]ז)[^.,!?\d]{0,25}"
    r"|(?:\bend(?:s|ing)? (?:in|with)\b|מסתיי(?:ם|מ\w+))[^.,!?\d]{0,25}(?!20[23]\d)"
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
    r"|\bב?איזה מודל (?:אתה |את )?(?:משתמשת?|רצה|רץ|עובדת?|מבוססת?)\b", re.I)
# "Can you learn from this call?" A small model said no. But not "Can I learn more about my bill?", and not "What if you
# made a mistake on my bill?"
ASKS_LEARN = re.compile(
    r"\b(?:do|can|will|could|are|did) you (?:\w+ ){,2}(?:learn(?:ing)?|improve|improving|get(?:ting)? better)"
    r"(?: (?:any|some)thing| new things| a lot)?"
    r"(?=\W*$|[?.!,]| (?:from|over time|after|by yourself|on your own|yourself|as you|with (?:each|every))\b)"
    r"|\bwhat (?:(?:happens|do you do) )?(?:if|when) you(?:['’]re| are| get| make| made)(?: \w+){,3}"
    r" (?:wrong|mistakes?)(?=\W*$|[?.!,])|\bdo you (?:ever |often )?make (?:any )?mistakes(?=\W*$|[?.!,])"
    r"|\b(?:אתה|את) (?:(?:יכולה?|גם|בכלל|באמת) )*(?:לומדת?|ללמוד|משתפרת?|להשתפר)"
    r"(?=\W*$|[?.!,]| (?:מ(?:ה?שיח|ה?טעו|מני|זה|זאת)|עם הזמן|לבד|תוך כדי))"
    r"|\bמה קורה (?:אם |כש)(?:אתה|את) (?:טועה|עושה טעו)", re.I)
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
# A live call has three more: "You have a late fee of ₪25, but I can cancel it for you." "Would you like two payments or
# three?" "Would you like to keep this add-on or remove it?"
LIVE_OFFERS = {**OFFERS, "waive_late_fee": OFFERS["waive_late_fee"] + r"|\bfee\b.*\b(?:cancel|remov|take)",
               "create_payment_plan": OFFERS["create_payment_plan"] + r"|\bsplit (?:it|this|that|the|your)\b"
                                      r"|\b(?:two|three|[23]) payments\b",
               "remove_add_on": OFFERS["remove_add_on"] + r"|\badd-on\b.*\b(?:cancel|remov|tak)\w* (?:it|this|that)\b"
                                r"|\btak(?:e|ing)\b.*\badd-on\b.*\boff\b|\badd-on (?:cancel|remov)"
                                r"|(?:סיר|בטל|וריד)(?: \w+){,2} ה?תוספת|תוספת.*(?:סיר|בטל|וריד) אותה"}
# "When do I have to pay the second part?" Nobody here knows.
ASKS_WHEN = re.compile(r"\bwhen(?:['’]s| (?:do|does|is|are|will|would|must|should)\b|\W*$)"
                       r"|\b(?:what|which) (?:day|date)\b|\bdue\b|\bhow long\b|\bמתי\b|\bתאריך", re.I)
# "I cannot remove it without your confirmation." A caller said yes to that three times. There is no tool for it.
YOUR_YES = re.compile(
    r"\b(?:without|needs?|requires?) your (?:\w+ )?(?:confirmation|permission|approval|consent|agreement|okay|OK)\b"
    r"|\bunless you (?:\w+ )?(?:confirm|agree|approve|ask|request|say (?:so|yes)|want|tell|cancel|remove)\b"
    r"|(?:בלי|ללא|צרי(?:ך|כה)) (?:את )?(?:ה?(?:אישור|הסכמה|רשות) שלך|אישורך|הסכמתך|רשותך)", re.I)
# What each of them is about, to see whether an answer speaks of it at all.
ABOUT = {
    "waive_late_fee": "fee|fine|קנס", "create_payment_plan": "plan|installment|תשלומים|פרוס",
    "send_payment_link": "link|קישור", "add_travel_bundle": "bundle|חביל", "turn_on_usage_alert": "alert|התרא",
    "apply_stay_discount": "discount|הנח", "give_credit": "credit|refund|זיכוי|החזר",
}
# And this is how a caller sounds who wants one of them. "I'm flying to London" is about the bundle for that, and "Can I
# pay it in two parts?" about a payment plan.
WISHES = {**OFFERS, "add_travel_bundle": r"travel|\bfly(?:ing)?\b|\btrip\b|\babroad\b|חו[״\"]?ל\b|\bטסה?\b|נוסע|טיסה",
          "waive_late_fee": OFFERS["waive_late_fee"] + r"|\b(?:take|remove|drop)(?: \w+){,4} fee\b",
          "create_payment_plan": OFFERS["create_payment_plan"] + r"|\b(?:split|spread)\b"
                                 r"|\bin (?:\w+ )?(?:parts|payments)\b"
                                 r"|\bpay\b[^.!?]{,80}\b(?:half|part of|every month|over time)\b"
                                 r"|לחלק|לפצל|חלקים|לשלם חצי"}
# "What will my phone cost in London?" No bill shows that, and "roaming" is right all the same. So the program doubts
# the reason for a call only if the caller asked about the bill, and never said a word about that reason.
MY_BILL = re.compile(
    r"\b(?:bills?|invoices?|charged?|charges|paying|pay (?:\w+ ){,4}more)\b|חשבון|חיוב|משל(?:ם|מת)\b", re.I)
CALLS_ABOUT = {
    "roaming": WISHES["add_travel_bundle"] + r"|\broam|\boverseas\b|\bholiday|\bvacation|נדידה|חופשה",
    "late_fee": r"\blate\b|איחור|קנס",
    # "Yes, please give me that discount" is not about the one that ended.
    "promo_ended": r"\b(?:my|introductory) (?:\w+ )?(?:discount|promo|deal)|מבצע|הנחה (?:שלי|שהיי?תה)"
                   r"|\b(?:discount|promo\w*|deal)\b[^.!?]{,40}\b(?:end|over\b|gone|stop|expire|disappear|r[ua]n out)",
    "extra_data": r"\bdata\b|\bgig|\bGB\b|\binternet\b|גלישה|אינטרנט|ג[׳']יגה",
    "add_on": r"\badd[- ]?ons?\b|\binternational\b|תוספת|לחו[״\"]?ל\b",
}
ASKS = re.compile(r"\?\W*$")               # the last thing it says is a question
# A question, but about nothing yet.
MORE_HELP = re.compile(r"\b(?:any|some)thing else\b|\bhow else\b|עוד משהו|משהו (?:אחר|נוסף)|במה עוד", re.I)
PARTS = re.compile(r"[.!?]+|,? (?:but|אבל) ")          # of an answer: "I can't do that, but I can do this."
# "I can cancel it for you." "Yes!" But "I can only cancel it if you've been here for five years" is no offer yet.
TIED = r"\bunless\b|\bif\b(?! you(?:['’]d| would)? (?:like|want|wish|prefer))|\bאלא\b|\bאם\b(?! (?:תרצ\w|אתה? רוצה))"
LIMITS = re.compile(rf"\b(?:only|or|רק|או)\b|{TIED}", re.I)
# "Offer a payment plan only for a bill above ₪400." A small model reads that and offers two payments for ₪144. The
# number comes from the rule that Rookie has learned. "I can't split it" and "for bills above ₪400" offer nothing.
ABOVE = re.compile(r"\bonly (?:\w+ ){,3}bills? (?:is )?(?:above|over|of more than|higher than) ₪?(\d+)", re.I)
# "... unless the customer has been with us for ten years." That is for the model to weigh, and the program stays out.
UNLESS = re.compile(r"\b(?:unless|except|but|also|even)\b|\bor (?!three\b|3\b)|[.!?]\W*(?!no exceptions\b)\w", re.I)
# "Yes, please set it up." In two payments or in three? Nobody has said that yet, and "I've been here for three years"
# doesn't say it either.
HOW_MANY = re.compile(r"(?:\b(?:two|three)\b|(?<!\d )\b[23]\b(?! ?\d)|ש(?:ני(?:ים)?|תי(?:ים)?|לוש[הת]?)\b)"
                      r"(?! (?:years?|weeks?|days?|times|kids|children|שנים|שבועות|ימים|פעמים|ילדים)\b)"
                      r"|\b(?:half|halves)\b|חצי", re.I)
SPLITS = re.compile(r"\bpayment plans?\b|\binstallments\b|\bsplit\b|\b(?:two|three|[23]) (?:payments|parts)\b"
                    r"|פריס|פרוס|לחלו?ק|\b[בל]תשלומים|(?:שני|שתי|שלושה|שלוש|[23]) תשלומים", re.I)
MIGHT = re.compile(r"\?|\b(?:I|we|you) (?:can|could)\b|\boptions?\b|יכול|אוכל|אפשר", re.I)
NO_SPLIT = re.compile(rf"{TIED}|n['’]t\b|\b(?:cannot|unable|not(?! a problem))\b|\bbills (?:above|over|of)\b"
                      r"|\b(?:לא|אין)\b(?!,)|מעל", re.I)
# "I can only send you a link, not installments." "I can only cancel fees in cases that don't apply here." Whoever knows
# the rules says no with that, and offers nothing. But "I can't cancel the fee, I can split the bill" does offer.
SAYS_NO = {
    "create_payment_plan": rf"(?:\b(?:no|not|cannot|unable|לא|אין)\b(?! (?:a )?problem)|n['’]t\b)[^,.!?]{{,60}}?"
                           rf"(?:{SPLITS.pattern})"
                           r"|\bif (?:it|the bill|your bill) (?:were|was)\b|אם (?:הוא|החשבון) היה\b",
    "waive_late_fee": r"\bonly (?:cancel|waive|remove) (?:late )?fees\b",
}
# "You'll need to contact our customer service team through our website." But that is who the caller is talking to.
SENDS_AWAY = (r"\byou(?:['’]ll|['’]d| will| would| may| might) (?:need|have|want) to (?:contact|visit|call|speak)\b"
              "|תצטר(?:ך|כי) (?:לפנות|להתקשר|לגשת)")
CAN_NOT = re.compile(r"\b(?:can(?:no|['’])t|unable|not able|(?:do not|don['’]t) have)\b(?! (?:understand|hear|follow))"
                     r"|\b(?:can only|only able to) (?:help|assist)\b.*"
                     r"|\b(?:is not|isn['’]t) (?:covered|part of|something I)\b|\b(?:not|isn['’]t) possible\b"
                     r"|\bno other (?:\w+ )?(?:options?|ways?|solutions?|arrangements?|possibilit\w+)\b"
                     "|לא (?:יכול|ניתן|אפשרי|נוכל|אוכל)|אינ(?:י|ני|נו) יכול|אי[ -]אפשר"
                     "|אין (?:לי|(?:כל |שום )?אפשרות)|באפשרותי"
                     rf"|יכולה? (?:לעזור )?רק.*|{SENDS_AWAY}", re.I)
# There are more ways to say no. "That's not something I can do." "We don't repair phones." "That needs a technician."
# "You'll find it on our website." Rookie knows no website, shop or technician, so then the caller is on their own.
A_NO = re.compile(
    rf"{CAN_NOT.pattern}|(?:\bnot|n['’]t) (?:be )?able\b|(?:\bnot|n['’]t) something (?:that )?(?:I|we)\b"
    r"|\b(?:I|we|team|department) (?:do(?:es)? not|do(?:es)?n['’]t) (?:\w+ )?"
    r"(?:handle|offer|sell|repair|fix|provide|deal|support|do|know)\b"
    r"|(?:\b(?:have|is)|['’]s) no (?:way|option|information)\b|\b(?:outside|beyond) (?:of )?(?:what|my|our)\b"
    r"|\bnot (?:the right (?:person|team|place)|(?:my|our) (?:service|job|area|department))\b|\baren['’]t part of\b"
    r"|\b(?:only|just) (?:here to )?(?:help|assist|handle|deal|do)\b.*|\bdeal only\b.*|\blimited to\b.*"
    r"|\b(?:technical|tech|support|repair|sales) (?:team|support|department|service)\b|\btechnician\b"
    r"|\bour (?:website|site|app|shops?|stores?)\b"
    r"|\b(?:visit|go to|take it to) (?:a|the|any) (?:\w+ )?(?:shop|store)\b"
    r"|(?:שירות|תמיכה|מוקד|צוות) ה?טכנית?\b|טכנאי|מעבדה|לא (?:ב|חלק מה)(?:תחום|אחריות|סמכות|שירות)"
    r"|לא (?:ה?שירות של|משהו ש)|(?:אני|אנחנו) לא (?:מטפל|עוסק|מתקנים|מוכר|מציע|יודע)"
    r"|(?:מטפל|עוסק|מסייע|עוזר)(?:ת|ים)? רק.*|אין מידע|\bלפנות (?!אלי)|\bפנ[היו] ל|\bבאתר\b|\bבאפליקציה\b", re.I)
# "I can't help with that." Those are the handbook's own words: "or if you cannot help".
NO_HELP = re.compile(r"\b(?:help|assist)(?: you)? with (?:that|this|it)\b|לעזור (?:לך )?עם זה", re.I)
# "Is there anything else you can do?" "I can only offer a payment link." To that question it is a no.
NOTHING_ELSE = re.compile(r"\b(?:can only|only able to|the only (?:\w+ )?(?:option|way|thing))\b"
                          r"|(?:האפשרות|הדרך|הדבר) היחיד", re.I)
# "I can't help with phones, only with bills." That no is about phones.
ONLY = re.compile(r"\bonly (?:with|for|about)\b.*|\bרק (?:עם|לגבי|על|ב\w+).*", re.I)
NOT_FREE = {"add_travel_bundle": re.compile(r"\bbundle|חביל", re.I)}      # so the caller has to know about it first
# What the skills are about. For the rest it has no answer, so there it may offer a person. "Happy holidays", "my phone
# broke", "it was fine", "install an app" and "due to water" are about something else.
A_FINE = r"(?:(?:a|the|this|that|your|my|any|late) fine|fine[ds])\b"
KNOWS_ABOUT = re.compile(
    rf"\b(?:bill|invoice|statement|charg|surcharg|debit|fee|{A_FINE}|penalt|late\b|overdue|due\b(?! to\b)|owed?\b"
    r"|price|rate\b|cost|expensive|cheap|spend\b|high(?:er)?\b|(?:go|goes|gone|going|went|put) up\b|raised\b"
    r"|pay|paid|plan\b|instal?lment|split|spread|afford|I['’]m broke\b|in(?:to)? (?:\w+ )?(?:parts|stages)\b|link\b"
    r"|from my (?:\w+ )?(?:card|account)\b|credit|refund|compensat|complain|money|shekel|discount|offer|promo|deal\b"
    r"|data\b|(?:mega|giga)byte|GB\b|limit\b|used? up\b|roam|abroad|overseas|travel|trip|holiday\b|vacation\b"
    r"|fly(?:ing)?\b|flight|add-on|alert)|₪"
    r"|חשבו[ןנ]|חיוב|קנס|איחור|איחרתי|פיגור|חייבת? לכם|מחיר|תעריף|יקר|זול|גבוה|\b(?:ה?על(?:ה|תה|ו|יתם))\b"
    r"|תשלו[םמ]|לשלם|שילמתי|לפרוס|לחלק|קישור|זיכוי|החזר|פיצוי|תלונה|להתלונן|כסף|שקל|הנח(?:ה|ות)|מבצע"
    r"|גלישה|מכסה|חו[״\"]?ל|חוץ לארץ|חופשה|\bטס(?:ה|ים|נו|תי)?\b|טיסה|חביל|תוספ(?:ת|ות)|התראה", re.I)
# A no to one of these comes from a rule, so it is an answer: "I can't cancel the late fee."
BY_RULE = re.compile(
    rf"\b(?:fees?\b|{A_FINE}|penalt|credit\b(?! card)|refund|compensat|discount"
    r"|promo|instal?lment|payment plan"
    r"|split\b|link\b|bundle|alert)|קנס|זיכוי|החזר|פיצוי|הנח(?:ה|ות)|תשלומים|לפרוס|לחלק|קישור|חבילת|התראה", re.I)
# "My phone was broken, so I paid late. Can you cancel it?" That is about the bill all the same.
ABOUT_A_BILL = re.compile(
    rf"{BY_RULE.pattern}|{MY_BILL.pattern}|\b(?:late|pay|paid|owe)\b|איחור|איחרתי|לשלם|שילמתי", re.I)
# No rule is about these. "I can't tell you the price of a new phone" leaves the caller alone with it, although there
# are rules about prices. The add-on is here because no tool takes it off.
NOT_COVERED = re.compile(
    r"\b(?:i?phones?\b(?! (?:plans?|calls?)\b)|handset|device|screen|batter(?:y|ies)\b|charger"
    r"|SIM\b|router|modem|signal\b|reception|coverage|antenna|mast|network|wi-?fi\b|internet|5G\b|apps?\b|password"
    r"|PIN\b|voicemail|spam|scam|fraud|prize|virus|hacked|(?:stop|keep) (?:calling|texting|sending)|privacy|jobs?\b"
    r"|warrant|insurance|shops?\b|stores?\b|branch|opening hours|address|contracts?\b|(?:delet|eras)\w* "
    r"|subscriptions?\b|(?:credit )?cards?\b|bank account|letters?\b|complaints?\b|names?\b|(?<!ID )numbers?\b|lines?\b"
    r"|(?:turn|switch) (?:\w+ ){,2}off\b|(?:switch|chang|compar|upgrad|downgrad)\w* [^.!?]{,30}\bplans?\b"
    r"|(?:cheaper|bigger|smaller|other|another|different|better|new|which) (?:\w+ )?plans?\b"
    r"|(?:more|add\w*) (?:\w+ )?(?:data|gigabytes?|GB)\b"
    r"|(?:send|sent|(?:e-?)?mail|print|cop(?:y|ies))\b[^.!?]{,30} (?:bills?|invoices?)\b"
    r"|(?:bills?|invoices?)\b[^.!?]{,15} (?:sent|post|e-?mail)\b"
    r"|(?:remov|cancel|tak(?:e|ing))\w*\b[^.!?]{,60} add-on)"
    r"|טלפו[ןנ]|מכשיר|מסך|סולל(?:ה|ות)|מטע[ןנ]|\bה?סים\b|קליטה|\bה?רשת\b|אינטרנט|ראוטר|נתב|אפליקצי|סיסמ\w+|תא ה?קולי"
    r"|ביטוח|חנו(?:ת|יות)\b|סני[ףפ]|שעות ה?פתיחה|כתובת|חוז(?:ה|ים)\b|מנוי|כרטיס|חשבון ה?בנק|תלונ(?:ה|ות)\b"
    r"|(?:מספר|קו) (?:חדש|נוסף|אחר)|(?:החליף|שנות|שדרג) (?:את )?ה?(?:חביל(?:ה|ות)|מסלול|תוכנית)", re.I)
# "Can you cancel it?" is about something from before, "Can you send me a new phone?" is not.
POINTS_BACK = re.compile(r"\b(?:it|that|this|them|these|those)\b|\b(?:אות[והםן]|זה|זאת|זו|אלה)\b", re.I)
END_IT = re.compile(
    r"\b(?:cancel|end|terminate|close|stop|quit)\b[^.!?]*\b(?:contract|subscription|account|line|number|service)\b"
    r"|(?:לבטל|לסיים|לסגור|לנתק|תבטלי?|תסגרי?)[^.!?]*(?:חוזה|מנוי|קו|מספר|שירות)", re.I)
# "Can I pay next month?" "Could you put it on hold?" "Are there any other options?" There are no rules for more time or
# for exceptions, so that is for a person too.
ANOTHER_WAY = re.compile(
    r"\b(?:on hold|skip|postpone|defer|delay|pause|freeze|suspend|extension|due date|deadline|more time)\b"
    r"|\bpay(?: (?:it|that|you|them|all|everything|(?:this|the|my) \w+))?"
    r" (?:later|(?:next|another) (?:week|month|day|time))\b"
    r"|\bother (?:\w+ )?(?:options?|ways?|solutions?|arrangements?|possibilit\w+)\b|\bmake an exception\b"
    r"|\b(?:any|some)thing else (?:that )?you (?:can|could) (?:do|offer)\b|\bwhat else can (?:you|I|we) do\b"
    r"|(?:אפשרו(?:ת|יות)|פתרון|דרך) אחר|עוד משהו ש(?:אפשר לעשות|(?:אתה|את) יכול)"
    r"|לדחות|דחיי?ה|להקפיא|לדלג|עוד (?:קצת |כמה )?(?:זמן|ימים)|(?:לשלם|אשלם)[^.!?]{0,20}(?:אחר כך|מאוחר|הבאה?)", re.I)
# "I'd like to offer you 10% off. Would you like that?" is one offer.
ASKS_ABOUT_THAT = re.compile(r"[.!]\s+(?=[^.!?]*\b(?:that|this|it|זה|כך|אות[והםן])\b[^.!?]*\?)")
# "I can help with bills, late fees, payment plans, and more" is a list, and none. "I can help you with that, Avi, if
# you'd like a payment plan" is one, and so is "help you with a payment plan, or would you prefer to pay it now?" (A
# limit like {,200} is for a model that goes round in circles.) To an angry caller the real model said: "I can only
# assist with specific actions like payment plans. Would you like me to connect you with someone?" That is one offer.
TOPICS = re.compile(
    r"\bonly (?:help|assist)(?: you)? with [^.!?]{,200} (?:like|such as)\b|"
    r"\b(?:help|assist)\b[^,.!?]{,200} with (?!that\b|this\b|it\b)[^,.!?]{,200}, (?!(?:and|or)\b)[^.!?]{,300}"
    r" (?:and|or)\b|(?:לעזור|לסייע)(?: לך| לכם)? ב[^,.!?]{,200}, (?!או )[^.!?]{,300}(?:, ו| או )", re.I)
# "Before I can help you with a payment plan, I need to verify your account" is none, either.
ID_FIRST = re.compile(rf"\b(?:before|once|after|first|verif\w*)\b|{TOPICS.pattern}|קודם|לפני|אחרי|לזהות", re.I)
# "I can help you with payment options. What are the last four digits of your ID?" offers nothing yet, either.
HELPS_FIRST = re.compile(ID_FIRST.pattern + r"|\b(?:help|assist)\b[^,.!?]{,200} with\b|לעזור|לסייע", re.I)
# "Yes, please. And my phone is broken." But not "OK, but how much is it?", "Yeah, maybe later" or "OK. Goodbye."
FIRST = r"^\W*(?:(?:oh|ah|hm+|great|right|perfect|good idea|well|please|thanks|אה|טוב|מעולה|בבקשה)\W+)*"
SAYS_YES = re.compile(
    FIRST + r"(?:yes|yeah|yep|yup|sure|certainly|definitely|absolutely|of course|OK|okay|al(?:l ?)?right"
    r"|fine(?=\W*(?:$|(?:by|with|pass|put|transfer|connect) me\b|do (?:it|that)\b|go ahead\b|thank))"
    r"|please do|please(?=\W*$)|go ahead|do (?:it|that)|let['’]?s do (?:it|that)|sounds (?:good|great|fine|perfect)"
    r"|(?:that|it) (?:would be|sounds) (?:good|great|fine|nice|perfect|lovely|helpful)"
    r"|I(?:['’]d| would) (?:like|love|appreciate) that"
    r"|great|perfect|כן|בטח|אוקיי?|סבבה|יאללה|בסדר|בשמחה|ברור|אשמח|נשמע (?:טוב|מצוין|מעולה)|בבקשה(?=\W*$)"
    r"|תעבירי? אותי)\b"
    r"(?!\W+right\W*$)(?!.*(?:n['’]t|\b(?:but|no(?! (?:problem|worries))|(?<!why )not|wait|first|before|how much"
    r"|(?:good)?bye|never ?mind|forget|leave it|thank(?:s| you) anyway|maybe|perhaps|later|another time|think about"
    r"|אבל|לא|רגע|קודם|כמה|להתראות|ביי|עזו[בי]|בכל זאת|אולי|אחר כך|א(?:חשוב|בדוק)|לחשוב))\b)", re.I | re.S)
# "Yeah, give me a day or two." "Sure, next time." "OK, let me ask my wife." There are too many of these for a list. So
# a yes is clear only if nothing is left of that sentence without these words. The model decides about the rest.
PLAIN = re.compile(
    r"\b(?:oh|yes|yeah|yep|yup|sure(?: thing)?|certainly|definitely|absolutely|of course|OK|okay|al(?:l ?)?right|right"
    r"|fine|well|please(?: do\b(?! (?:it|that)\b))?|then|now|today|finally|immediately|great|good|cool|nice|perfect"
    r"|lovely|helpful|idea|sounds|exactly"
    r"|thanks?(?: you)?(?: (?:so|very) much| a lot| for (?:asking|(?:your|the) \w+))?"
    r"|(?:do|add) (?:it|that|the (?:travel )?bundle)(?: (?:to|on) my \w+)?|put it on my \w+|go (?:ahead|on|for it)"
    r"|why not|let['’]?s do (?:it|that)|no (?:problem|worries)|I(?:['’]ll| will) (?:take it|do (?:it|that))"
    r"|I['’]?m (?:ready|sure)|I (?:agree|think so|have time|(?:want|need) (?:it|that|help))"
    r"|(?:for|with|by) me|for \w+ (?:days?|months?)"
    r"|I(?:['’]d| would) (?:(?:like|love|appreciate) (?:it|that)(?: very much)?|be (?:glad|grateful|happy))"
    r"|(?:if|as soon as) possible|away"
    r"|(?:that|it)(?:['’]s| is|['’]d (?:be|help)| would (?:be|help)| works| sounds| makes sense)"
    r"(?: (?:exactly )?(?:what|why) I(?:['’]m)? \w+| the one)?|if you (?:can|could|would)"
    r"|(?:in )?(?:two|three|2|3)(?: (?:payments|parts|installments|months))?"
    r"|כן|בטח|בשמחה|ברור(?: שכן)?|אשמח|אוקיי?|סבבה|יאללה|בסדר(?: גמור)?|טוב|מעולה|מצוין|נשמע|בבקשה|אז|זה|עכשיו|היום"
    r"|תודה(?: רבה| על \w+)?|אם (?:אפשר|תוכלי?)|אין בעיה|יש לי זמן|אני (?:מסכים|מסכימה|מוכן|מוכנה)|יעזור"
    r"|תעשי? (?:את זה|זאת)|תוסי(?:ף|פי)(?: (?:לי|את זה|אותה)){,2}|ב?(?:שני|שתי|שניים|שלושה|שלוש)(?: תשלומים)?)\b", re.I)
# "OK. And my phone is broken." is a yes and one more wish. "OK. And how much is it?" is not.
AND_MORE = re.compile(r"\b(?:and|also)\b|\bו(?=\w)", re.I)
A_QUESTION = re.compile(r"\?|\b(?:why|what|when|where|how|which|without|if)\b|\bו?(?:למה|מה|מתי|איפה|איך|כמה)\b", re.I)
# After an OK that goes for the whole line: "OK. Why did my bill go up?" After a yes it goes for the first sentence.
OK_FIRST = re.compile(FIRST + r"(?:OK|okay|al(?:l ?)?right|fine|well|great|perfect|אוקיי?|בסדר|סבבה|טוב)\b", re.I)
# "Yes, get me somebody who can fix it." "OK, I'll hold." So they want the colleague.
TO_TALK = re.compile(
    r"\b(?:somebody|someone|person|human|colleague|manager|supervisor|specialist|agent|representative)\b"
    r"|\b(?:talk|speak) (?:to|with)\b(?! my\b)"
    r"|\b(?:pass me on|(?:pass|put) me (?:over|through)|(?:transfer|connect) me)\b"
    r"|\bI(?:['’]ll hold| will hold|['’]?m waiting)\W*$|אני אחכה\W*$"
    r"|לדבר עם|מישהו|נציג|מנהל|בן אדם|תעבירי?\b", re.I)
# "Send me the link, then." Rookie offered it two answers ago, and the caller comes back to it. Both of these are free.
# But "a link for a smaller amount" is something else.
ORDERED = {
    "waive_late_fee": WISHES["waive_late_fee"],
    "send_payment_link": r"\b(?:send|text|give|get)(?: \w+){,4} link\b"
                         r"(?! (?:for|with) (?:\w+ ){,2}(?:smaller|lower|less|half|part|different|another|other)\b)"
                         r"|\blink,? please\b"
                         r"|(?:שלחי?|לשלוח)(?: \w+){,4} ה?(?:קישור|לינק)(?! ל(?:חצי|חלק|סכום (?:קטן|נמוך|אחר))\b)",
}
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
# "Take it off my bill!" "I want it removed." But not "Don't remove it", and not "I don't want to cancel it".
TAKE_OFF = re.compile(
    r"(?<!n['’]t )(?<!\bnot )(?<!n['’]t want to )(?<!\bnot want to )"
    r"\b(?:cancel|delete|remove|(?:get|take)(?=[^.!?]{,60}\b(?:off|rid)\b))\b"
    r"|(?<!n['’]t )\b(?:need|want|like)\b[^.!?]{,60}\b(?:cancell?ed|deleted|gone|off|removed)\b"
    r"|\bstop charging\b|\bתפסיק[יו]? לחייב\b"
    r"|(?<!\bאל )(?<!\bלא רוצה )\b(?:ש?ת(?:וריד|סיר|בטל|וציא|מחק)[יו]?|ל(?:הוריד|הסיר|בטל|הוציא|מחוק))\b", re.I)
LEAVES_OPEN = re.compile(r"n['’]t\b|\b(?:not?|never|how|why|when|if|לא|אל|איך|למה|מתי|אם)\b", re.I)
BYE_HE = re.compile(r"להתראות|\bביי\b|יום (?:טוב|נעים)|לילה טוב|זה הכו?ל")       # then it learns how to say that
# "Thanks, goodbye." But not "Before we say goodbye, one more thing."
SAYS_BYE = re.compile(
    r"^(?!.*(?:\bbefore\b|\bwait[,.!]|\bone more\b|\banother\b|רגע|לפני ש|עוד (?:משהו|דבר|שאלה)))"
    r".*(?:\b(?:good ?)?bye\b|להתראות|\bביי\b)", re.I | re.S)
# "No, that's all. Thank you." That is a goodbye, too. But "That's it" may be about a bill.
NOTHING_MORE = re.compile(
    r"^(?=.*\b(?:no|nope|nothing|thanks|thank you|לא|תודה)\b)"
    r"(?:\W*(?:no|OK|okay|great|thanks|thank you|לא|תודה)\b[^.!?]{,30}[.!]+)?"       # "No, that explains it. ..."
    r"\W*(?:(?:no|nope|OK|okay|great|perfect|well|thanks|thank you|I think|לא|תודה|טוב|אוקיי)\b\W*)*"
    r"(?:that(?:['’]?s| is| was| will be) (?:all|it|everything)|(?:I have |there['’]?s )?nothing else|I['’]?m all set"
    r"|זה הכו?ל)\b(?: (?:for (?:now|today)|I (?:need|want)(?:ed)?|to (?:ask|know|add)|להיום))*"
    r"(?:\W*(?:thanks|thank you|תודה)\b[^.!?]*)?(?:[.!]+\s*(?:thanks|thank you|have a|you['’]ve|תודה)\b[^.!?]*)*"
    r"[^\w?]*$", re.I | re.S)
# "I'm hanging up now." "I'm done with this nonsense!" An angry caller says it like that. But "Give me my money back, or
# I'm hanging up" waits for an answer, and "I'm done with this add-on" is a wish.
HANGS_UP = re.compile(
    r"(?:^|[.!?])(?![^.!?]*\b(?:or|if|unless|before|until|או|אם)\b)[^.!?]*?"
    r"(?:\bI(?:['’]?m| am|['’]?ll| will| have| want| need)\b(?: \w+){,3} hang(?:ing)? up\b"
    r"|\b(?:just|please) hang up\b|\bout of my face\b|(?<!don['’]t )\bleave me alone\b"
    r"|\bI(?:['’]?m| am) done(?: talking)?(?: (?:to|with) (?:you|this|that))?(?: (?:nonsense|call|conversation))?"
    r"(?: (?:now|here))?(?=\W*(?:[.!,]|$))"
    r"|אני (?:כבר )?(?:מנתקת?|אנתק)|(?:תעזוב|תעזבי|עזוב) אותי)", re.I)
# "Yes, please. Goodbye." is a yes all the same. "OK. Goodbye." is not.
YES_BYE = re.compile(r"^(\W*(?:yes|yeah|yep|please|do (?:it|that)|go ahead|כן|בבקשה|בטח)\b.*?)"
                     r"\W*(?:\b(?:good ?)?bye\b|להתראות|\bביי\b).*$", re.I | re.S)
# What a small model wants to know then: "Before you go, may I ask why you called today? It helps us improve."
NOT_NOW = re.compile(
    r"\banything else\b[^.!?]{,200}\?"
    r"|\b(?:why|what|reason)\b[^.!?]{,200}\b(?:call(?:ed|ing)?|contact|today)\b[^.!?]{,200}\?"
    r"|\b(?:log|record|note)\b[^.!?]{,200}\b(?:call(?:ed|ing)?|contact|reason)\b"
    r"|\bhelps? (?:us|me)\b[^.!?]{,200} (?:improve|better)\b|\bbefore (?:you|we|I)\b[^.!?]{,200}(?:\?|\bmake sure\b)"
    r"|עוד משהו[^.!?]{,200}\?|לפני ש[^.!?]{,200}\?|סיבת ה|(?:למה|מדוע) התקשרת", re.I)
# "I apologize for the confusion." The caller knows of none, if the answer before was held back.
SORRY = re.compile(
    r"^\W*(?:I(?:['’]m| am)? (?:apologi[sz]e|sorry)|(?:my )?apologies|sorry) for (?:that|(?:the|any|my) (?:confusion"
    r"|error|mistake|misunderstanding|oversight))[^.!?,]*[.!]\s*"
    r"|^\W*(?:סליחה|(?:אני )?(?:מתנצלת?|מצטערת?)) על ה?(?:בלבול|טעות|אי[ -]ה?הבנה)[^.!?,]*[.!]\s*", re.I)
# What goes on inside is not for callers: skills, and the reason that Rookie has to log for every call.
THE_CALL = r"(?:this|your|our|the) (?:call|contact|conversation)\b"
INSIDE = re.compile(
    rf"\b(?:log(?! in\b)|logged|logging|recorded?)\b[^.!?]*\b(?:reason\b|{THE_CALL})"
    r"|\bcall reason\b|\bskills?\b|\b[a-z]+_[a-z_]+\b|\buse [\"“'‘]\w+[\"”'’]"
    r"|סיבת ה(?:שיחה|פני+ה)|מיומנו|כישור", re.I)
# "I'll log this as a billing inquiry." "So the reason for our call is an add-on." That is paperwork too. But a
# complaint or a request that it logs is a false promise, and that is another matter.
NOTING = r"(?<!you )(?<!you to )(?<!want to )(?<!please )\b(?:log(?:g(?:ed|ing))?|not(?:ed?|ing)|record(?:ed|ing)?)"
PAPERWORK = re.compile(
    rf"{NOTING} (?:(?:this|it|that) (?:as|down)|this \w+ inquiry|the reason for {THE_CALL}|(?:that|why) you called)\b"
    rf"(?!.*\b(?:request|ticket|complaint))|\breason for {THE_CALL} (?:is|was)\b(?!.*\?)", re.I)
# "You'll receive confirmation details shortly." The small model said so after 21 of 25 payment plans, and nothing
# comes. "You'll receive three equal payments"? No, the caller pays them. But a payment link comes, and so does a
# message "when you reach 80%".
BY_MAIL = re.compile(r"\bconfirmation|\be-?mail|\bletter|\bsms\b|אישור ב|מייל|מסרון", re.I)     # a rule that says so
MESSAGE = r"(?:confirm\w*|details|instructions|e-?mails?|letters?|texts?|sms|messages?|notifications?)"
COMES = (r"(?:(?:you(?:['’]ll| will| should)(?: \w+)? (?:get|receive)"
         r"|(?:we|I)(?:['’]ll| will)(?: \w+)? (?:send|text|e-?mail) you)"
         rf" (?!it\b|them\b)(?:(?!links?\b)[^\s.!?]+ ){{0,4}}?{MESSAGE}\b"
         r"|(?:an? |the |your )?(?:\w+ )?(?:confirmation|details|instructions) (?:will be|is|ha(?:s|ve) been) sent\b"
         r"|you(?:['’]ll| will)(?: \w+)? receive (?:\w+ ){1,3}(?:payment(?:s| amounts)|installments)\b"
         r"|(?:תקבלי?|יישלחו?|ישלחו?|נשלחו?) (?:(?!קישור|לינק)[^.!?])*(?:אישור|פרטים|הודע[הת]|הוראות|מייל|מסרון)"
         r"|(?:אישור|הודעת אישור|(?:ה?פרטים|הוראות)(?: \w+)?) (?:יישלחו?|ישלחו?|נשלחו?))"
         r"(?![^.!?]*(?:\b(?:links?|when|if|once)\b|קישור|לינק|כאשר|\bכש|\bאם\b))")
NOTHING_COMES = re.compile(rf"(^\W*{COMES}[^.!?]*[.!?]*\s*$|(?:,? and |,? ו)(?=\w){COMES}[^.!?]*)", re.I)
# Unless the caller has just asked: "Do you record this call?" "What skills do you have?"
ASKS_INSIDE = re.compile(r"\b(?:record|log|skill)|מקליט|מוקלט|הקלט|מיומנו|כישור", re.I)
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
                   r"|\bis (?:that|this|it) (?:OK|okay|all ?right|fine)\b|אעביר|אחבר|להעביר|לחבר|רוצה|תרצ\w|בסדר", re.I)
SOMEONE = re.compile(r"\b(?:transfer|connect|escalat)\w*|\b(?:colleague|specialist|manager|supervisor|someone|person)\b"
                     "|(?:עביר|חבר|קשר) אות|נציג|מנהל|מישהו", re.I)
PLAIN_NO = re.compile(r"\W*NO\b\W*")      # how a no begins in a language that is not checked: it is told to do that


def not_covered(text: str) -> set:
    """Which of the things in NOT_COVERED a text speaks of, by the first letters: "phones" are the same as "a phone".
    Two of Rookie's first rules say "and name what changed" and "knows their name", but they are not about names."""
    found = " ".join(NOT_COVERED.findall(re.sub(r"\b(?:and|their) name\b", "", text)))
    return {word.rstrip("s")[:4] for word in re.findall(r"[a-z]{3,}", found.lower())} - {"the"}


def asks_for_a_person(text: str) -> str:
    """ "now", if the caller clearly wants to be passed on. "or", if they want something else first: "Give me my money
    back, or let me speak to your manager!" And nothing, if they don't, or if it is not clear."""
    if NO_ROBOT.search(text):
        return "now"
    for sentence in re.split(r"[.!?]+", text):
        if JUST_THAT.search(sentence):
            return "now"
        second = False
        for part in re.split(r"(,|;|:|\b(?:and|but|so|or|otherwise)\b|\b(?:או|אחרת)\b)", sentence, flags=re.I):
            second = second or part.lower() in ("or", "otherwise", "או", "אחרת")
            if PASS_ME_ON.search(part) and not NOT_THAT.search(part):
                return "or" if second else "now"
    return ""


def plain_yes(text: str) -> bool:
    """Nothing but a yes, or a yes and one more wish. Each phrase is taken out once, so no line takes long."""
    first, *more = AND_MORE.split(text, maxsplit=1)
    return not (re.search(r"\w", PLAIN.sub("", first)) or "?" in first or more and A_QUESTION.search(more[0]))


def clear_offers(text: str) -> set:
    """What the text says that Rookie can do, without an "if": "I can cancel the fee, but I can't send you a phone." """
    clear = [one for one in PARTS.split(text) if OFFERING.search(one) and not LIMITS.search(one)]
    return {action for action, like in LIVE_OFFERS.items() if any(re.search(like, one, re.I) for one in clear)}


def needs_only_a_yes(text: str) -> tuple:
    """Where the text says that the caller's yes is all that is missing, and for what. "The add-on is a paid service. I
    can't remove it without your confirmation": the thing itself may be in a sentence before."""
    for sentence in re.finditer(r"[^.!?]+[.!?]*", text):
        if YOUR_YES.search(sentence[0]):
            about = " ".join(text[:sentence.end()].split())
            return sentence.start(), {action for action, like in LIVE_OFFERS.items() if re.search(like, about, re.I)}
    return None, set()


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
