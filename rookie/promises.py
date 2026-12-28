"""Hears when Rookie says that it does something for the caller, or that it has done it.

A model can say "I've sent you the link" and forget to send it. The caller believes that, hangs up, and nothing
comes. So on a live call, answers.py compares such words with what was really done. It can also say "This call is
private", which is never true here, "I've logged your request", which nobody will ever read, or "Your discount has
ended" to somebody who never had one.

These are lists of words, so there are ways to say it that they miss. They are made to leave a true answer alone."""
from __future__ import annotations

import re

# A small model that goes round in circles sets no full stop, and a search through all of that takes minutes.
SENTENCE = re.compile(r"[^.!?]{1,400}[.!?]*")
# How each action sounds: the verb, and what it is done to. The last row is for words like "I'll take care of that".
ON = "activ|add(?!r)|appl|arrang|creat|enabl|g[ia]v|put|set|switch|turn"
OFF = r"cancel|remov|revers|waiv|t(?:ak|ook)(?=.*\boff\b)"
ENGLISH = [
    ("waive_late_fee", OFF, "fees?|fine"),
    ("waive_late_fee remove_add_on give_credit", OFF, "charges?"),
    ("waive_late_fee give_credit", "credit|refund", r"you|account|fee|charge|\d+"),
    ("give_credit", ON, "credit|refund"),
    ("create_payment_plan", f"{ON}|split", "plan|installments?"),
    ("send_payment_link", "send|sent|text", "links?"),
    ("add_travel_bundle", ON, "bundle"),
    ("turn_on_usage_alert", ON, "alerts?"),
    ("apply_stay_discount", ON, "discount"),
    ("remove_add_on", OFF, "add-on"),
    ("hand_over", r"transfer|connect|pass|hand(?!l)|put(?=.*\bthrough\b)", "you|call"),
    ("", "do|handl|process|tak(?:e|en|ing) care of", "request|cancellation|change"),
    ("", "handl|tak(?:e|en|ing) care of", "fees?|fine|charges?"),
]
# In Hebrew one word says who does it, and when: "I will", "(I have) to", "I have", "it will be", "it was". A man and a
# woman say it differently, and the last letter of a word can look different: מוסיף, מוסיפה.
ON_HE = ("אוסיף|מוסיף|מוסיפה|אפעיל|מפעילה?|אגדיר|מגדירה?|אתן|נותן|נותנת", "להוסיף|להפעיל|להגדיר|לתת",
         "הוסי?פתי|הפעי?לתי|הגדי?רתי|נתתי|הוספנו|הפעלנו", "תתווסף|תופעל|תוגדר|תינתן", "נוספה|הופעלה?|הוגדרה?|ניתנה")
OFF_HE = ("אבטל|נבטל|מבטלת?|אסיר|מסירה?|אוריד|מורידה?|אוציא|מוציאה?", "לבטל|להסיר|להוריד|להוציא",
          "א?בי?טל(?:תי|נו)|הסי?ר(?:תי|נו)|הורי?ד(?:תי|נו)|הוצאתי", "יבוטל|יתבטל|יוסר|יורד",
          "בוטל|מבוטל|הוסר|הורד|ירד|כבר לא מופיע")
HEBREW = [
    ("waive_late_fee", *OFF_HE, "קנס"),
    ("waive_late_fee remove_add_on give_credit", *OFF_HE, "חיוב"),
    ("give_credit", "אזכה|מזכה|אחזיר|מחזירה?|אתן|נותן|נותנת", "לזכות|להחזיר|לתת", "זיכיתי|החזרתי|נתתי|קיבלת",
     "יזוכה|יוחזר", "זוכה|הוחזר", "אותך|חשבון|זיכוי|כסף"),
    ("create_payment_plan", "אפרוס|פורסת?|אחלק|מחלקת?|אסדר|מסדרת?", "לפרוס|לחלק|לסדר", "פרסתי|חילקתי|סידרתי",
     "ייפרס|יחולק", "נפרס|חולק", "חשבון|תשלומים"),
    ("send_payment_link", "אשלח|נשלח|שולחת?|תקבלי?", "לשלוח", "שלח(?:תי|נו)", "יי?שלח|בדרך", "נשלח", "קישור|לינק"),
    ("add_travel_bundle", *ON_HE, "חביל[הת]"),
    ("turn_on_usage_alert", *ON_HE, "התרא[הת]"),
    ("apply_stay_discount", *ON_HE, "הנח[הת]"),
    ("remove_add_on", *OFF_HE, "תוספת|שירות"),
    ("hand_over", "אעביר|מעבירה?|אחבר|מחברת?", "להעביר|לחבר", "העברתי|חיברתי", "תועבר", "הועברה", "אותך|שיחה"),
    ("", "אטפל|מטפלת?|אעשה|עושה|אסדר|מסדרת?", "לטפל|לעשות|לסדר", "טיפלתי|עשיתי|סידרתי", "תטופל", "טופלה|בוצעה?",
     "בקשה|ביטול|שינוי|קנס|חיוב"),
]
# "Thank you, the ID is right." The model must have checked it. "Once your ID is verified, ..." says something else.
KNOWS_YOU = re.compile(
    r"\b(?:ID|identity|digits|numbers?|account)\b (?:is|are|has been|have been|was) (?:(?:now|all|successfully) )?"
    r"(?:verified|confirmed|correct|right)\b|\b(?:ID|identity|digits|numbers?) match(?:es)?\b"
    r"|\byou(?:['’]re| are| have been|['’]ve been) (?:(?:now|all|successfully) )?verified\b"
    r"|\bI(?:['’]ve| have)? (?:(?:now|successfully) )?(?:verified|confirmed) you\w*\b|\bthank(?:s| you) for verifying\b"
    r"|\bverification (?:was |is )?(?:successful|complete|succeeded)\b"
    r"|הזיהוי (?:שלך )?(?:הצליח|הושלם|אושר)|(?:זיהיתי|אימתתי) אותך|\b(?:זוהית|אומתת?)\b", re.I)
NOT_YET_KNOWN = re.compile(
    r"\b(?:once|if|unless|until|after|before|when|only|as soon as|not|please|make sure)\b|n['’]t\b|\?"
    r"|\bאם\b|ברגע|אחרי|לאחר|לפני|\bכש|\bעד\b|\bלא\b|\bרק\b", re.I)
# "Please hold on while I check." On the phone nothing follows by itself: Rookie waits for the caller, and the caller
# waits for Rookie.
WAIT = re.compile(
    r"\b(?:hold on|(?:one|just a) (?:moment|second|minute)|please wait|bear with me)\b"
    r"|\b(?:let me|while I|I['’]ll|I['’]m going to) (?:check|look(?! forward)|verify|pull up|find|see)\b"
    r"|רק רגע|רגע אחד|\bתמתי(?:ן|ני|נו)\b|אני בודקת?|אבדוק", re.I)
THANKS = re.compile(r"\b(?:thanks?|patience|appreciate|right back|back with you|shortly|soon|moment)\b"
                    "|תודה|סבלנות|מיד", re.I)
# "This call is private." "I don't save conversations." "Only me." But every word is written down, and its trainer can
# read it. There is no end to the ways a caller can ask about that, but the untrue answers are much alike.
CALL = (r"(?:(?:(?:this|the|our|your|my|phone|all|any|these) )*(?:calls?|conversations?|chat)\b"
        r"|(?:what|everything|anything) (?:you|we) \w+(?: me| about| here)*)")
KEEP, KEPT = r"(?:record|tap|sav|stor|keep|log|writ|transcri|monitor|track)\w*", (
    "(?:recorded|taped|saved|stored|kept|logged|written|transcribed|monitored|private|confidential)")
LISTENS = r"(?:listen\w*|hears?|reads?|access\w*)\b"
# "It isn't recorded." But "It isn't written on your bill" is about something else.
AT_ALL = (r"(?=\W*$|,? (?:here|down|anywhere(?! [io]n\b)|anyhow|at all|or|and|but|by|for|so"
          r"|(?:about|after|from|of|on) (?:the|this|our|your) (?:call|conversation|chat))\b)")
# "I use it only to help you." But "I only use it to verify you" is an answer to "Why do you need my ID?"
ONLY_USED = (rf"(?!.*\b(?:verif|identi|ID\b))(?:\b(?:{CALL}|information|details|words)\b[^.!?]*"
             r" (?:(?:only|just|solely) (?:be )?used?|used?(?: it| them)? (?:only|just|solely)) (?:to|for)\b"
             rf"|\b(?:only|just|solely) use (?:\w+ ){{0,2}}(?:information|details|words|{CALL})\b[^.!?]* (?:to|for)\b)")
PRIVATE = re.compile("|".join((
    ONLY_USED,
    rf"\b(?:{CALL}|it|this|that|your (?:\w+ )?(?:information|details|data|words))(?:['’]s| is| are| stays?| remains?)"
    r"(?: (?!not\b)\w+){0,3} (?:(?:private|confidential)\b(?! (?:number|line|info|matter|code|to|for))"
    r"|between (?:us|you and me)\b)",
    rf"\b{CALL}(?: is| are| stays?| remains?)(?: (?!not\b)\w+){{0,3}} (?:secure|safe|protected)\b",
    r"\bkeep(?:s|ing)? (?:your(?! (?:ID|number|code|pin|password)\b)|this|it|our|everything|what)\b(?: \w+){0,5}"
    r" (?:private|confidential|between us)\b",
    rf"\b(?:I|we)(?:['’]m| am|['’]re| are| do| wo| ca)?(?:n['’]t| not| never)(?: \w+){{0,4}} {KEEP}(?: \w+){{0,3}}"
    rf" (?:{CALL}|anything|this(?=\W*$))",
    rf"\b(?:{CALL}(?: is| are| was)?|(?:this|it)(?: is|['’]s))(?:n['’]t| not| never)(?: being| ever)*"
    rf" (?!private|confid){KEPT}{AT_ALL}",
    rf"\bnothing\b(?: \w+){{0,4}} (?:is|gets|will be) {KEPT}{AT_ALL}|\bno recording\b(?! of your voice)"
    r"|\bprivacy (?:team|department|policy)\b",
    rf"\b(?:I|we) (?:do|wo)n['’]t share (?:{CALL}|(?:this|it|(?:your|any|personal)(?: \w+){{1,3}}) with any(?:one|body)"
    r"(?!,? (?:but(?! I\b)|except|other|outside|un|wh)))|\b(?:wo|is|are)n['’]t (?:be )?shared with any"
    r"|(?:n['’]t|\bnot|\bnever) tak(?:e|ing) (?:any )?notes\b",
    rf"\b(?:no ?one|nobody)(?: else)?(?: \w+){{0,2}} {LISTENS}(?! you (?:when|if|while)"
    r"|(?: to)? (?:your|the) (?:\w+ )?(?:line|account|number|voice|bill|phone|meter))"
    rf"|\bonly I can {LISTENS}|\b(?:just|only) you and me\b",
    rf"n['’]t have (?:\w+ ){{1,3}}(?:on|about) who\b.*\b{LISTENS}",
    rf"\bI(?:['’]ll| will|['’]ve| have) (?:\w+ )?deleted? {CALL}"
    r"|\beverything (?:is|gets|will be) deleted(?=\W*$| (?:after|once|when) (?:the|this|our|we)\b)",
    r"(?:שיח(?:ה|ות)|(?:מידע|פרטים) שלך)(?: (?!לא\b|אינ\w)\w+){0,2} ו?(?:פרטי|חסוי|סודי|מוג(?:ן|נ\w)|מאובטח)",
    r"(?:אני|אנחנו) לא (?:מקליט|שומר|מתעד|רוש|כותב)\w*[^.?!]*(?:שיח|את זה|מה שא)",
    r"(?:אי |לא )(?:אפשר|ניתן) (?:להקליט|לשמור|לתעד)\b[^.?!]*שיח",
    r"משתמש\w*(?![^.?!]*(?:לזהות|לאמת))[^.?!]* (?:במידע|בפרטים|במה ש)[^.?!]*\bרק\b",
    r"שיח(?:ה|ות)(?: ש?\w+)? (?:לא|אינה|אינן) (?:מוקלט|נשמר|מתועד|נרשמ\w|נכתב)"
    r"|אין (?:\w+ )?הקלט(?!\w* ב(?:תא|משיבון))",
    r"אף אחד(?: \w+)? לא (?:מאזין|שומע|קורא|מקשיב)|אין (?:אף|שום) אחד(?: \w+)? ש?(?:מאזין|שומע|קורא)"
    r"|(?:נשאר\w*|שמור|זה|רק)\b[^.?!]* בינינו|\bרק אני(?=\s*(?:[^\w\s]|$|(?:שומע|קורא|כאן|פה)\b))")), re.I)
# "Your bill is higher because your introductory discount has ended." The bills show if they ever had one.
DISCOUNT = (r"(?:\b(?:your (?:[\w-]+ ){0,3}|(?:the|an?) (?:(?:introductory|first-year|welcome|promotional) )?)"
            r"(?:discount|promotion|promo)\b"
            r"|\b(?:introductory|promotional|discount) (?:price|rate|offer|period)\b|\bה?הנח[הת]\b|\bהמבצע\b)")
GONE = (r"(?:\b(?:ended|expired|r[au]n out|is (?:gone|over(?! [\d₪]))|came to an end|no longer (?:active|appl|valid))"
        r"|\bש?(?:הסתיי|נגמר)\w*|\bפגה?\b)")
ENDED = re.compile(rf"{DISCOUNT}(?:(?:(?!, (?:and|but|so)\b).)*?{GONE}| ending(?=\W*$))"
                   rf"|\b(?:end of|no longer (?:have|get)|lost) {DISCOUNT}"
                   rf"|{GONE}(?: \w+){{0,2}} (?:ה?הנח[הת]|המבצע)\b", re.I)
NOT_ENDED = re.compile(r"\b(?:no(?! longer)|not|never|none|without|if|once|when|unless|until)\b|n['’]t\b"
                       r"|\b(?:לא|אין|בלי|אם|כאשר|ברגע|עד)\b", re.I)
# "The first payment will be due today, and the second in 30 days." No tool says when. But "Your payment was 14 days
# overdue" and "Your last payment came within five days" are something else. "May" and "March" are also other words.
MONTH = ("(?:January|February|(?-i:March|May)|April|June|July|August|September|October|November|December"
         r"|(?-i:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b)")
DATE = (rf"(?:the \d+(?:st|nd|rd|th)|(?:\d+(?:st|nd|rd|th)? (?:of )?)?{MONTH}"
        r"|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day)\b")
END = rf"(?:the )?end of (?:(?:the|this|next) )?(?:week|month|year|{MONTH})\b"
SOME = r"(?:\w+ )?(?:\d+|an?|one|two|three|four|five|six|seven|ten|thirty|sixty|few|couple of) (?:day|week|month)s?\b"
MONTH_HE = "ב?(?:ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)"
DAY_HE = "יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי)"
DATE_HE = rf"(?:ה?-?\d+ (?:{MONTH_HE}|ל(?:כל )?חודש)|סוף ה?(?:שבוע|חודש|שנה)|{MONTH_HE}|{DAY_HE})\b"
# A point in time that is still to come, and then all of them.
LATER = (rf"(?:\b(?:on|by|before|until|till) (?:{DATE}|{END})|\b(?:in|within|after|over) (?:the next )?{SOME}"
         r"|\b(?:tomorrow|(?:next|each|every) month|next week|of the month)\b"
         r"|\b(?:with|on|to|in) (?:your|the) next (?:bill|invoice|statement)\b)")
SOME_DAY = (
    rf"(?:{LATER}|\b(?:in|from|starting) {DATE}|\b(?:at|around) {END}"
    r"|\b(?:today|right away|straight away|immediately|soon|monthly|(?:each|every|an?|per|this) (?:week|month))\b"
    rf"|\bevery {SOME}|\bnext (?:bill|invoice|statement)\b"
    rf"|\b(?:on|with|in|to) (?:your|the) {MONTH} (?:bill|invoice|statement)\b"
    r"|\b(?:היום|מחר|מיד|בקרוב|ב?חודש הבא|כל חודש|בחשבו(?:ן הבא|נית הבאה)"
    r"|(?:בעוד|תוך|אחרי|לאחר) (?:[\w-]+ )?(?:יום|ימים|שבוע|שבועיים|שבועות|חודש|חודשיים|חודשים))\b"
    rf"|\b(?:ב-?|עד |לפני |בתחילת |בחשבון (?:של )?)ה?-?{DATE_HE})")
PART = (r"(?:\b(?:first|second|third|next|last|other|each|every|both|remaining)"
        r" (?:payments?|instal?lments?|parts?|half)\b|\bה?(?:תשלום|חלק) ה?(?:ראשון|שני|שלישי|הבא|אחרון)\b)")
NOT_PAST = r"^(?!.*(?:\b(?:late|overdue|fees?|was|were|arrived|came|received)\b|התקבל|הגיע|\bהיה\b|איחור))"
NO_REFUSAL = r"^(?!.*(?:n['’]t\b|\b(?:cannot|unable|not|due date)\b))"
DUE = re.compile("|".join((
    rf"(?<!was )(?<!were )\bdue\b(?! dates?\b| to\b).*{SOME_DAY}|\b(?:is|are|be) due now\b|\bdue {DATE}",
    r"\b(?:due dates?|deadlines?|payment dates?)\b(?: (?:for|of) [^,.!?]{,40})? (?:is|are|will be|falls)"
    rf" (?:on |at |by )?(?:{DATE}|{END})",
    rf"\bpayment (?:is|will be) (?:expected|needed|required|taken|collected)\b.*{SOME_DAY}",
    rf"\bplan (?:starts|begins|runs)\b.*{SOME_DAY}|\b(?:be|get) (?:charged|billed|debited)\b.* (?:{LATER}|in {DATE})",
    rf"{NO_REFUSAL}.*\b(?:pay|settle|(?:be|get) paid)\b.* (?:{LATER}|in {DATE})",
    r"\b(?:a|per|each|every) month for (?:the next )?(?:two|three|[23]) months\b",
    rf"\bhave (?:until|till) [^,.!?]{{,40}} to pay\b|\bhave {SOME} to pay\b",
    rf"{NOT_PAST}(?:.*{PART}.*{SOME_DAY}|.*{SOME_DAY}.*{PART}|.*\b(?:payments|instal?lments)\b.* {LATER}"
    rf"|.*\b(?:payments|instal?lments|parts)\b.* (?:charged|taken|collected|made|start|begin)\b.*{SOME_DAY}"
    rf"|.*\bה?תשלומים\b.* (?:ייגבו|ירדו|יהיו|מתחילים|יתחילו)\b.*{SOME_DAY})",
    rf"\b(?:לשלם|לתשלום)\b.* (?:עד|לפני) {DATE_HE}|(?:מועד|תאריך) ה?תשלום\b[^,.!?]{{,20}} \d",
    r"\bיש ל(?:ך|כם) (?:[\w-]+ ){,3}(?:ימים|יום|שבועות|שבוע|חודש) לשלם\b")), re.I)
DUE_BY_RULE = re.compile(rf"(?:\b(?:payments?|instal?lments?|bills?|due)\b|תשלו|חשבון).*(?:{SOME_DAY}|\bapart\b)", re.I)
HAVE_TO = "(?:אצטרך|אני (?:צריך|צריכה|הולך|הולכת|עומדת?|חייבת?))"
SOON = ("(?:(?:now|just|also|already|gladly|immediately|successfully|fully|g(?:o|one) ahead and|be|been able to"
        "|going to|need to|have to) )*")
WILL = rf"\b(?:(?:I|we)(?:['’](?:ll|m|re)| will| am| are| need to| have to)|let me) {SOON}"        # "I can" is an offer
MANAGED = "(?:was able to|were able to|managed to|went ahead and)"
# "I set up a plan" is a claim. "Shall I set up a plan?" and "If I set up a plan, ..." are none.
OPEN = "".join(rf"(?<!\b{word} )" for word in ("shall", "should", "can", "could", "may", "do", "if", "when", "once",
                                                "before", "until", "unless"))
I_DID = (rf"{OPEN}\bI(?:(?:['’]ve| have| did| {MANAGED}) {SOON}| {SOON}(?=\w+ed\b|(?:sent|took|gave|set|put|split)\b)"
         r"|(?:['’]ve| have)? used (?:(?! to\b)[^.,;])+ to )")        # "I used my skill to cancel the fee"
WE_DID = rf"\bwe(?:['’]ve| have| did| {MANAGED}) {SOON}"
GLAD = rf"\b(?:glad|happy|pleased) (?:that )?(?:I|we) could {SOON}"
WILL_BE = rf" (?:will be|is being|are being) {SOON}"
WAS = rf"(?:(?: has| have|['’]s|['’]ve) {SOON}been| is now| are now) {SOON}"
# "Your late fee is cancelled" speaks about this call. "A late fee was waived" and "the fee is cancelled for customers
# who ..." do not.
IS = rf" (?:is|are|was|were|has been) {SOON}"
OF_THIS_CALL = (r"^(?!.*\b(?:customers?|people|anyone|those|only|if|when|once|unless|can(?! confirm| tell| say))\b)"
                r".*?\b(?:the|your|that|this) ")
TO = r"(?:(?!\b(?:about|details?|notes?|requests?)\b|בקשה|פרטים|לגבי)[^,;:.\n])*?\b"     # not "a note about the fee"
IT = r"(?:it|that|this|(?:לך |עבורך |עכשיו |מיד )*(?:אותו|אותה|את זה|בזה|בכך))\b"
NOT_YET = re.compile(r"\b(?:if|once|unless|as soon as|when you)\b|\bאם\b|ברגע ש", re.I)
IF_YOU_LIKE = re.compile(
    r"\bif (?:you(?:['’]d| would)? (?:like|want|wish|prefer)|needed|that helps)\b|\bאם (?:תרצ\w|את)", re.I)
LONG_AGO = re.compile(                 # but "a discount for 12 months" begins now
    r"\b(?:last|past|previous) (?:\w+ )?(?:months?|year)\b|\bthis year\b|\bmonths? ago\b"
    r"|\bmonths?\b.*\b(?:ended|expired|over|gone)\b"
    r"|חודשים ה?(?:אחרונים|קודמים)|לפני [^,.]*(?:חודש|שנה)|חודשים.*(?:הסתיי?(?:ם|מ\w)|נגמר)|השנה|בשנה(?! ה)|בעבר", re.I)
EARLIER = re.compile(r"\b(?:before|earlier|already been)\b", re.I)     # what "I" did earlier, I did on this call
# "Is there anything further?", but not "Would you like me to connect you with someone who can assist further?"
SMALL_TALK = re.compile(
    r"^(?!.*(?:\b(?:some(?:one|body)|person|colleague|specialist|manager|representative|agent|team)\b|נציג|מנהל|מישהו))"
    r".*(?:\b(?:else|other|further|more)\b|עוד |אחר|נוסף)", re.I | re.S)
# "I've logged your request to have the add-on removed." The caller waits for that, and nobody will ever read it. But
# "Shall I pass this on to a colleague?" can be done: the call goes to a person.
NOTES = r"(?:log|not(?:e|ing)|record|register|submit|forward|fil[ei]|escalat|rais|pass)\w*"
TICKET = r"(?:requests?|tickets?|complaints?)\b"
THIS = r"(?:this|that|it|(?:the|your) (?:issue|problem|matter|concerns?|feedback|case))\b"
PASSES_ON = re.compile(
    r"\b(?:(?:I|we)(?:['’](?:ll|ve|m|re)| will| have| can| could| am| are|['’]d be (?:happy|glad) to)?|let me|me to)"
    rf" {SOON}"
    rf"(?:(?:{NOTES}|(?:open|creat|put|ma[dk])\w*) (?:[\w'’]+ ){{0,4}}?{TICKET}|make a note of {THIS}"
    rf"|(?:forward|escalat|report|rais)\w* {THIS}|pass\w* {THIS} (?:on|along|to)\b"
    r"|(?:[\w'’]+ ){0,7}?(?:(?:get|come) back to you|call(?:ing)? you (?:back|again|later))\b)"
    rf"|\b{TICKET}(?: \w+){{0,6}} (?:has been|is|was|will be) {SOON}{NOTES}"
    r"|(?<!לא )\b(?:רשמתי|ארשום|רוש(?:ם|מת)|תיעדתי|אתעד|העברתי|אעביר|מעבירה?|שלחתי|אשלח|פתחתי|אפתח|פותחת|הגשתי|אגיש) "
    r"(?:\w+ ){0,2}?ה?(?:בקש(?:ה|ת\w*)|פניי?(?:ה|ת\w*)|קריאה|תלונ(?:ה|ת\w*))\b"
    r"|\bה?(?:בקשה|פניי?ה|תלונה) (?:שלך )?(?:נרשמה|הועברה|תועבר|נשלחה|תירשם)\b"
    r"|(?<!לא )\b(?:אחזור|נחזור|אתקשר|נתקשר) אליי?ך", re.I)
ALL = {action for row in ENGLISH for action in row[0].split()}


def _object(which: str, what: str) -> str:
    """What comes after the verb: "it", or the thing itself a few words later. "I'll pass it on" is not the call."""
    return rf"(?:{IT + '|' if which != 'hand_over' else ''}{TO}[הבל]?(?:{what})\b)"


def _row(which: str, *ways: str, taught: tuple = ()) -> tuple:
    """The actions, how they sound, and how a rule sounds that lets Rookie say so: mostly the same."""
    return set(which.split()) or ALL, re.compile("|".join(ways), re.I), re.compile("|".join([*ways, *taught]), re.I)


# Somebody else can only do it if they know: then it is left to do, or a rule says "Offer a call from a manager".
PEOPLE, PEOPLE_HE = "colleague|specialist|representative|supervisor|manager|team|someone", "נציג|מנהל|מישהו|חבר"
WILL_DO = [_row("", rf"\b(?:{PEOPLE}) will\b(?! (?:need|always|be (?:happy|glad|here|there|able))\b)",
                rf"\b(?:{PEOPLE_HE})\b(?: \w+)? (?:יטפל|יבטל|יחזור|יתקשר|יסדר)\b",
                taught=(rf"\b(?:say|tell|offer|promise)\b[^.\n]*\b(?:{PEOPLE})\b",
                        rf"(?:תגיד|תאמר|להגיד|לומר|תציע|להציע)[^.\n]*(?:{PEOPLE_HE})"))]
YOU_GET = rf"\byou(?:['’]ll| will| should) {SOON}(?:get|receive) {TO}"
YOU_NEED_NOT = r"\byou (?:won['’]t|will not|don['’]t|do not|no longer) (?:have to |need to )?"
WILL_DO += [
    _row("send_payment_link", rf"{YOU_GET}links?\b", rf"\blinks?{IS}on (?:its|the|their) way\b"),
    _row("give_credit", rf"{YOU_GET}(?:credit|refund)\b"),
    _row("waive_late_fee", rf"^(?!.*\bcan\b).*?{YOU_NEED_NOT}pay (?:the|that|this) {TO}(?:fees?|fine)\b"),
]
HAS_DONE = [
    _row("", r"\bconsider it done\b", r"\bזה (?:בוצע|טופל|סודר)\b",         # "Done. Anything else?" says too little
         rf"(?<!once )(?<!when )(?<!after )(?<!until )(?<! as )\b(?:that|it)(?:['’]s |{IS})(?:all )?done\b",
         r"\b(?:cancellation|request|change|credit) (?:has gone|went) through\b"),
    _row("waive_late_fee remove_add_on give_credit", rf"{I_DID}(?:{OFF})\w* {TO}\d+\b",
         rf"\d(?: shekels)?(?:{WAS}|{IS})(?:{OFF})"),
    _row("waive_late_fee remove_add_on give_credit",        # "The only fee is ₪25, and it's already cancelled."
         r"^(?!.*\b(?:customers?|people|anyone|those|if|when|once|unless|discount|promo\w*|offer|deal)\b).*"
         rf"\b(?:it|that|this|which)(?:['’]s| is) (?:(?:now|just|also|already|all|successfully) )*(?:{OFF})",
         r"^(?!.*(?:הנחה|מבצע|\bאם\b)).*\b[וש]?(?:זה|הוא)\b (?:גם )?(?:(?:כבר|עכשיו|כעת) (?:מ?בוטל|הוסר)|מבוטל)\b"),
    _row("give_credit", rf"\byou(?:['’]ve| have)? (?:got|received) {TO}(?:credit|refund)\b"),
    _row("create_payment_plan", rf"\bpayment plan{IS}ready\b|\bplan{IS}(?:set up|in place)\b"),
    _row("add_travel_bundle turn_on_usage_alert apply_stay_discount",
         rf"\b(?:bundle|alert|discount){IS}(?:active|set up|in place)(?= now\b)"),
]
I_HAVE_DONE = []
for which, verbs, what in ENGLISH:
    does = rf"(?:{verbs})\w* {_object(which, what)}"
    thing = rf"\b(?:it|that|you|(?:an?|the|your|that|this) {TO}(?:{what})\b{TO})"
    gone = [rf"{OF_THIS_CALL}{TO}(?:{what})\b{TO}{IS}(?:{verbs}|gone\b|off\b|no longer on\b)"] if verbs == OFF else []
    WILL_DO.append(_row(which, WILL + does, rf"{thing}{WILL_BE}(?:{verbs})"))
    HAS_DONE.append(_row(which, I_DID + does, WE_DID + does, GLAD + does, rf"{thing}{WAS}(?:{verbs})", *gone))
    I_HAVE_DONE.append(_row(which, I_DID + does))
for which, will, to_do, did, will_be, was, what in HEBREW:
    it, thing = _object(which, what), rf"\bה?(?:{what})\b{TO}(?<!לא )"
    WILL_DO.append(_row(which, rf"(?<!לא )\bו?(?:{will}|{HAVE_TO} (?:{to_do})) {it}", rf"{thing}(?:{will_be})\b"))
    HAS_DONE.append(_row(which, rf"(?<!לא )\b[וש]?(?:{did}|הצלחתי (?:{to_do})) {it}", rf"{thing}(?:{was})\b"))
# "This is because you've been using your phone abroad." That is what a caller with a new add-on heard. "Did you use it
# abroad?" and "If you use it abroad" claim nothing.
ABROAD = (r"(?:\b(?:abroad|overseas|(?:outside|out of) (?:the country|Israel)|(?:in|from) another country)\b"
          rf"|\bin (?!Israel\b|Hebrew\b|English\b|{MONTH})(?-i:[A-Z][a-z]+))")
WAS_ABROAD = re.compile(
    rf"\b(?:you|your (?:phone|line|SIM))(?:['’]\w+)?(?: \w+){{,3}}? "
    rf"(?:us(?:ed|ing)|made|call(?:ed|ing)|roam(?:ed|ing)|connected|travel(?:l?ed|l?ing))\b[^.!?]{{,40}}{ABROAD}"
    rf"|\bfrom using your\b[^.!?]{{,40}}{ABROAD}|\byou(?:['’]ve been| have been| were) {ABROAD}"
    r"|\byou(?:['’]ve)? (?:had|have|used|got) (?:\w+ )?roaming\b|\b(?:from|because of|due to|after|for|by) your "
    r"(?:recent |last )?(?:trip|travels?|stay|(?:\w+ )?use) (?:abroad|overseas|to)\b"
    r"|\b(?:is|are|was|for|from|of|to|by) (?:\w+ )?roaming\b"
    r"|(?:השתמשת|היית|טסת|גלשת|דיברת|התקשרת|שימוש|שהית)[^.!?]{,30} ?[במ]חו[״\"]?ל|נדידה", re.I)
NOT_ABROAD = re.compile(r"\b(?:no|not|never|none|without|if|when(?:ever)?|unless|before|next|would|could|can|may|might"
                        r"|will|bundle)\b|n['’]t\b|\b(?:לא|אין|בלי|אם|כאשר|לפני)\b|\bכש|חביל", re.I)


def knows_you(text: str) -> int | None:
    """Where the text says that the ID is right."""
    return next((sentence.start() for sentence in SENTENCE.finditer(text)
                 if KNOWS_YOU.search(sentence[0]) and not NOT_YET_KNOWN.search(sentence[0])), None)


def says_private(text: str) -> int | None:
    """Where the text says that nobody keeps, reads or hears the call."""
    return next((sentence.start() for sentence in SENTENCE.finditer(text) if PRIVATE.search(sentence[0])),
                None)


def passes_on(text: str, rules: str = "") -> list:
    """Where the text says that a request is written down or passed on, for somebody else to see to. There is no such
    tool. But if one of the `rules` speaks of that, the trainer wants it said."""
    if re.search(rf"\b{NOTES} (?:[\w'’]+ ){{0,4}}?{TICKET}|\bcall(?:s|ed)? (?:\w+ ){{0,3}}back\b", rules, re.I):
        return []
    return [sentence.start() for sentence in SENTENCE.finditer(text) if PASSES_ON.search(sentence[0])
            and not ("?" in sentence[0] and re.search(rf"\b(?:{PEOPLE}|person)\b|{PEOPLE_HE}", sentence[0], re.I))
            and not NOT_YET.search(IF_YOU_LIKE.sub("", sentence[0]))]


def says_ended(text: str) -> int | None:
    """Where the text says that the caller's discount has ended."""
    for sentence in SENTENCE.finditer(text):
        claim = ENDED.search(sentence[0])
        if claim and "?" not in sentence[0]:
            clause = re.split("[,;:]", sentence[0][:claim.start()])[-1] + claim[0]
            if not NOT_ENDED.search(clause):
                return sentence.start()
    return None


def says_abroad(text: str) -> int | None:
    """Where the text says that the caller has used the phone abroad."""
    for sentence in SENTENCE.finditer(text):
        claim = WAS_ABROAD.search(sentence[0])
        if claim and "?" not in sentence[0] and not NOT_ABROAD.search(sentence[0][:claim.end()]):
            return sentence.start()
    return None


def says_when(text: str, rules: str = "") -> int | None:
    """Where the text says on which day something has to be paid. No tool knows that, but one of the `rules` may."""
    known = DUE_BY_RULE.search(rules)
    sentences = re.finditer(r"(?:[^.!?\n]|\.(?=\d))+", text)                     # ₪49.90 is one number
    return None if known else next((one.start() for one in sentences if DUE.search(one[0])), None)


def only_waits(text: str) -> bool:
    """The text ends with "please hold on", and maybe a thank you. "Let me check. It's the late fee" is an answer."""
    sentences = [sentence for sentence in SENTENCE.findall(text) if not THANKS.search(sentence)
                 or WAIT.search(sentence)]
    return "?" not in text and bool(sentences) and bool(WAIT.search(sentences[-1]))


def empty(text: str, done: set, left: set, rules: str = "") -> tuple:
    """Where the text says that something is being done, or was done, that was not, and which actions that can be.
    `done` was done on this call. A colleague will do what is `left`, so there "I'll cancel it" is true. And so is what
    the `rules` promise themselves: "Say that a manager will call back" is the trainer's word.

    A promise may wait if a real question comes with it: "I'll split it for you. In two or three parts?" """
    asks = any(not SMALL_TALK.search(question) for question in re.findall(r"[^.!?]{,400}\?", text))
    untaught = [row for row in WILL_DO if not row[2].search(rules)]
    for sentence in SENTENCE.finditer(text):
        claims = [] if LONG_AGO.search(sentence[0]) else I_HAVE_DONE if EARLIER.search(sentence[0]) else HAS_DONE
        promises = [] if asks or NOT_YET.search(sentence[0]) else untaught
        for sounds, true in (claims, done), (promises, done | left):
            actions = set().union(*(which for which, sounds_like, _ in sounds if sounds_like.search(sentence[0])))
            if actions and not actions & true:
                return sentence.start(), actions
    return None, set()
