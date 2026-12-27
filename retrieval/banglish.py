"""Query normalisation so the tools work in Bangla and Banglish (constraint: bangla_only).

Teachers type, or dictate, in Bangla script, Banglish (Bangla written in Latin letters,
spelled any way), English words written in Bangla script ("সিএসই", "মিডটার্ম"), and
numbers said digit by digit ("চার এক এক পাঁচ").
BM25 only matches tokens that are spelled the same, so we:

  1. drop question words that match nothing useful ("kobe", "কবে", "hobe", "what"),
  2. join spoken digit words into numbers ("char ek ek panch" -> 4115),
  3. add every spelling we know for each concept the query mentions
     ("porikkha" -> exam examination পরীক্ষা ...).

English-only queries are returned UNCHANGED, so English callers (clients/nightly.py)
rank exactly as they did on the starter server.
"""
import re
import unicodedata

from .text import BN_TO_ASCII, tok_stem

WORD = re.compile(r"[a-z0-9ঀ-৿]+(?:-[a-z0-9]+)*")
BANGLA = re.compile(r"[ঀ-৿]")

# Each line is one concept: every spelling a speaker or transcriber might produce,
# plus the words the notices themselves use. Any one of them pulls in all of them.
CONCEPTS = [
    # exams and results
    "exam examination পরীক্ষা পরীক্ষার porikkha porikha poriksha pariksha parikkha porikkhar exm এক্সাম ইগজাম",
    "midterm mid মিডটার্ম মিড মধ্যবর্তী midtarm midturm",
    "final চূড়ান্ত ফাইনাল churanto churanto chuRanto fainal",
    "result results ফলাফল রেজাল্ট fol folafol folaphol rezalt rejalt",
    "published প্রকাশ prokash prokas prokashito",
    "routine schedule রুটিন সময়সূচি somoysuchi shomoysuchi rutin routin",
    "test টেস্ট ct",
    "question প্রশ্ন proshno prosno",
    # classes and courses
    "class ক্লাস klas klass",
    "cancelled canceled cancel বাতিল batil baatil ক্যানসেল kansel",
    "makeup make মেকআপ mekap mekup",
    "moved revised postponed rescheduled পিছিয়ে pichiye sorano সরানো changed পরিবর্তন poriborton",
    "course কোর্স kors",
    "semester সেমিস্টার semister simester সেম sem",
    "room রুম কক্ষ kokkho",
    "lab laboratory ল্যাব lyab labe",
    # dates and deadlines
    "deadline due last date তারিখ শেষ tarikh tarik shesh sesh ডেডলাইন dedline",
    # money
    "fee fees ফি ফির fi taka টাকা beton বেতন",
    "scholarship stipend বৃত্তি উপবৃত্তি britti upobritti স্কলারশিপ skolarship",
    # equipment loans (the personal notice IIT-2026-221 is one of these)
    "return returned ফেরত ফেরৎ ferot ferat pherot feroth ferot",
    "borrowed borrow loan ধার dhar dhaar",
    "equipment যন্ত্র jontro sorjam সরঞ্জাম",
    "usb ইউএসবি iusbi",
    "hub হাব hab",
    # registration, forms, ids
    "registration register নিবন্ধন রেজিস্ট্রেশন nibondhon nibondon registrasion rejistreshon",
    "form ফরম forom",
    "fill পূরণ puron puran fillup",
    "apply application আবেদন abedon abedan",
    "id card পরিচয়পত্র কার্ড porichoypotro porichoy kard আইডি",
    "admission ভর্তি vorti bhorti",
    # campus life
    "hall আবাসিক হল abashik abasik hol residential",
    "seat সিট asan বরাদ্দ boraddo",
    "guest অতিথি otithi",
    "night রাত raat",
    "bus বাস",
    "holiday vacation ছুটি chuti chhuti বন্ধ bondho closed",
    "winter শীতকালীন শীত shitkalin sitkalin sheetkalin",
    "victory বিজয় bijoy bijay",
    "day দিবস dibos dibosh",
    "library লাইব্রেরি গ্রন্থাগার পাঠাগার laibreri pathagar",
    "books বই boi",
    "lost found হারানো harano hariye হারিয়ে",
    "late overdue দেরি deri dery",
    "fine penalty জরিমানা jorimana",
    "conduct rules আচরণবিধি নিয়ম niyom niom",
    "mobile phone মোবাইল ফোন",
    "wifi wi-fi ওয়াইফাই internet ইন্টারনেট",
    # clubs and events
    "club ক্লাব klab",
    "competition contest প্রতিযোগিতা protijogita protiyogita kompetishon",
    "programming প্রোগ্রামিং programing",
    "sports sport ক্রীড়া খেলা khela krira krida",
    "cultural সাংস্কৃতিক sangskritik shangskritik songskritik",
    "debate বিতর্ক bitorko bitarka",
    "workshop ওয়ার্কশপ workshap",
    "seminar সেমিনার seminer",
    "internship attachment ইন্টার্নশিপ intarnship",
    "thesis থিসিস",
    "teaching assistant টিএ",
    "student students শিক্ষার্থী ছাত্র chhatro chatro",
    # teachers' work (the client is a faculty agent)
    "teacher teachers শিক্ষক shikkhok sikkhok",
    "invigilation guard গার্ড ইনভিজিলেশন invijilation porjobekkhon",
    "duty ডিউটি diuti dewti",
    "roster রোস্টার rostar",
    "paper papers question প্রশ্নপত্র পেপার proshnopotro prosnopotro proshnopatro",
    "submission submit জমা joma",
    "grade grades marks গ্রেড নম্বর gred nombor",
    "committee কমিটি komiti",
    "meeting সভা মিটিং sobha shobha miting",
    "moderation মডারেশন moderesan",
    "academic একাডেমিক ekademik",
    "confidential গোপনীয় goponiyo",
    "router রাউটার rauter",
    "projector projectors প্রজেক্টর projektor",
    "quotation কোটেশন দরপত্র kotation",
    "usage use ব্যবহার babohar byabohar",
    # course names as they are said in Bangla ("ডেটা স্ট্রাকচার" = Data Structures)
    "data ডেটা ডাটা",
    "structures structure স্ট্রাকচার",
    "software সফটওয়্যার সফটওয়ার",
    "project প্রজেক্ট projekt",
    "defence defense ডিফেন্স",
    "architecture আর্কিটেকচার",
    "database ডাটাবেস ডেটাবেস",
    "web ওয়েব",
    "engineering ইঞ্জিনিয়ারিং",
    "machine মেশিন",
    "learning লার্নিং",
    "distributed ডিস্ট্রিবিউটেড",
    "systems system সিস্টেম",
    "discrete ডিসক্রিট",
    "mathematics math ম্যাথ গণিত",
    "quality কোয়ালিটি",
    "management ম্যানেজমেন্ট",
    # names written in Bangla script
    "cse সিএসই",
    "msse এমএসএসই",
    "bsse বিএসএসই",
    "iit আইআইটি",
    # months
    "january জানুয়ারি januari",
    "february ফেব্রুয়ারি februari",
    "march মার্চ marc",
    "april এপ্রিল epril",
    "may মে",
    "june জুন jun",
    "july জুলাই julai",
    "august আগস্ট agost",
    "september সেপ্টেম্বর septembor",
    "october অক্টোবর oktobor",
    "november নভেম্বর novembor",
    "december ডিসেম্বর disembor disember",
    # semester ordinals ("৭ম" is tokenised as "7ম")
    "1st first প্রথম ১ম prothom",
    "2nd second দ্বিতীয় ২য় ditiyo dwitiyo",
    "3rd third তৃতীয় ৩য় tritiyo",
    "4th fourth চতুর্থ ৪র্থ choturtho",
    "5th fifth পঞ্চম ৫ম ponchom",
    "6th sixth ষষ্ঠ ৬ষ্ঠ shoshtho sosto",
    "7th seventh সপ্তম ৭ম soptom shoptom",
    "8th eighth অষ্টম ৮ম oshtom",
]

# Question and filler words in Bangla, Banglish and English: they carry no topic.
STOPWORDS = set("""
kobe koto ki kি kothay kotha kon keno kivabe kemne ache achhe hobe hoy hoyeche er r ta ti
theke dite dibo jabe korte korbo amar ami amake amader bolo bolun janao jante chai please
plz ar o na je ei oi sei kono naki to tumi apni bhai vai
কবে কত কী কি কোথায় কোন কেন কিভাবে আছে হবে হয় আমার আমি আমাকে বলো বলুন জানাও দয়া করে
এর দিতে যাবে চাই জানতে প্লিজ
when what which where who whom why how is are was were the a an of for my i me do does did
will would be been to in on at there any about tell please can could should
""".split())

DIGIT_WORDS = {
    "শূন্য": "0", "এক": "1", "দুই": "2", "তিন": "3", "চার": "4", "পাঁচ": "5", "ছয়": "6", "সাত": "7", "আট": "8", "নয়": "9",
    "shunno": "0", "sunno": "0", "shunyo": "0", "zero": "0", "ek": "1", "dui": "2", "tin": "3", "teen": "3",
    "char": "4", "chaar": "4", "panch": "5", "pach": "5", "paanch": "5", "choy": "6", "chhoy": "6", "soy": "6",
    "sat": "7", "saat": "7", "at": "8", "aat": "8", "aath": "8", "noy": "9", "nou": "9", "noi": "9",
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
# Day numbers, as they are spoken in dates ("একুশ ডিসেম্বর" = 21 December).
DAY_WORDS = dict(zip(
    "দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আঠাশ ঊনত্রিশ ত্রিশ একত্রিশ".split(),
    range(10, 32)))
DAY_WORDS.update(zip(
    "dosh egaro baro tero choddo ponero sholo sotero atharo unish bish ekush baish teish chobbish ponchish chhabbish satash athash unotrish trish ekatrish".split(),
    range(10, 32)))

BANGLISH_SUFFIXES = ("gulo", "guli", "der", "er", "ra", "te", "ke", "r", "e")


def _nfc(s):
    return unicodedata.normalize("NFC", s.lower())


def _skeleton(w):
    """Spelling-tolerant key for Banglish: kh->k, sh->s, doubled letters merged, vowels dropped.
    'porikkha', 'porikha' and 'pariksha' all become 'prk'."""
    w = w.replace("ksh", "k").replace("kkh", "k")
    for a, b in (("kh", "k"), ("sh", "s"), ("ph", "f"), ("bh", "b"), ("th", "t"), ("dh", "d"), ("chh", "c"), ("ch", "c"), ("w", "o")):
        w = w.replace(a, b)
    w = re.sub(r"(.)\1+", r"\1", w)
    return w[0] + re.sub(r"[aeiouy]", "", w[1:]) if w else w


# English words, as they appear in the notices themselves: these never count as a Bangla signal.
ENGLISH = {
    "exam", "examination", "midterm", "mid", "final", "result", "results", "published", "routine", "schedule", "test",
    "question", "class", "cancelled", "canceled", "cancel", "makeup", "make", "moved", "revised", "postponed",
    "rescheduled", "changed", "course", "semester", "sem", "room", "lab", "laboratory", "deadline", "due", "last", "date",
    "fee", "fees", "scholarship", "stipend", "return", "returned", "borrowed", "borrow", "loan", "equipment", "usb", "hub",
    "registration", "register", "form", "fill", "apply", "application", "id", "card", "admission", "hall", "residential",
    "seat", "guest", "night", "bus", "holiday", "vacation", "closed", "winter", "victory", "day", "library", "books",
    "lost", "found", "conduct", "rules", "mobile", "phone", "wifi", "wi-fi", "internet", "club", "competition", "contest",
    "programming", "sports", "sport", "cultural", "debate", "workshop", "seminar", "internship", "attachment", "thesis",
    "teaching", "assistant", "student", "students", "cse", "msse", "bsse", "iit", "january", "february", "march", "april",
    "may", "june", "july", "august", "september", "october", "november", "december", "1st", "2nd", "3rd", "4th", "5th",
    "6th", "7th", "8th", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ct",
    "teacher", "teachers", "invigilation", "guard", "duty", "roster", "paper", "submission", "submit", "grade",
    "grades", "marks", "late", "later", "papers", "overdue", "fine", "penalty", "projector", "projectors", "quotation", "usage", "use", "data",
    "structures", "structure", "software", "project", "defence", "defense", "architecture", "database", "web",
    "engineering", "machine", "learning", "distributed", "systems", "system", "discrete", "mathematics", "math",
    "quality", "management", "committee", "meeting", "moderation", "academic", "confidential", "router",
}


# Build lookups: exact spelling -> concept, stemmed Bangla spelling -> concept, Banglish skeleton -> concept.
_EXACT, _SKELETON = {}, {}
for _i, _line in enumerate(CONCEPTS):
    for _w in _line.split():
        w = _nfc(_w).translate(BN_TO_ASCII)
        _EXACT.setdefault(w, _i)
        for s in tok_stem(w):
            _EXACT.setdefault(s, _i)
        if w.isascii() and w.isalpha() and len(w) >= 4 and w not in ENGLISH and len(_skeleton(w)) >= 3:
            _SKELETON.setdefault(_skeleton(w), _i)  # only Banglish spellings get a fuzzy key


def _concept(token, fuzzy=True):
    """Concept index for a token, or None. Tries exact, Bangla-stemmed, Banglish suffix-stripped, then skeleton."""
    if token in _EXACT:
        return _EXACT[token]
    for s in tok_stem(token):
        if s in _EXACT:
            return _EXACT[s]
    if token.isascii() and token.isalpha():
        for suf in BANGLISH_SUFFIXES:
            if token.endswith(suf) and len(token) - len(suf) >= 3 and token[: -len(suf)] in _EXACT:
                return _EXACT[token[: -len(suf)]]
        if fuzzy and len(token) >= 4:
            return _SKELETON.get(_skeleton(token))
    return None


ENGLISH_STOP = set("""when what which where who whom why how is are was were the a an of for my i me do does
did will would be been to in on at there any about tell please can could should""".split())


def _join_digits(tokens):
    """['char', 'ek', 'ek', 'panch'] -> ['4115']. A lone digit word stays as it was ('at' and 'ek' are also words)."""
    out, run = [], []

    def flush():
        if len(run) >= 2:
            out.append("".join(DIGIT_WORDS.get(t, t) for t in run))
        else:
            out.extend(run)
        run.clear()

    for t in tokens:
        if t in DIGIT_WORDS or (t.isdigit() and len(t) == 1):
            run.append(t)
        else:
            flush()
            out.append(t)
    flush()
    return out


def is_bangla_or_banglish(tokens, text):
    """True when the question has Bangla script or at least one Banglish word."""
    if BANGLA.search(text):
        return True
    for t in tokens:
        if t in ENGLISH or t in ENGLISH_STOP:
            continue
        if t in STOPWORDS or t in DAY_WORDS or _concept(t, fuzzy=False) is not None:
            return True
    return len(_join_digits(tokens)) < len(tokens)  # two or more spoken digit words in a row


def normalize_query(query):
    """Return (query_for_bm25, changed). English-only queries come back unchanged (never_break)."""
    text = _nfc(query).translate(BN_TO_ASCII)
    tokens = WORD.findall(text)
    if not is_bangla_or_banglish(tokens, text):
        return query, False
    kept, extra, seen = [], [], set()
    for t in _join_digits(tokens):
        if t in DAY_WORDS:
            t = str(DAY_WORDS[t])
        if t in STOPWORDS:
            continue
        kept.append(t)
        c = _concept(t)
        if c is not None and c not in seen:
            seen.add(c)
            extra.extend(CONCEPTS[c].split())
    # Each spelling once: BM25 counts repeated query words again, and the common Bangla words
    # (জমা, শেষ, তারিখ) would otherwise outweigh the rare words that pick the right notice.
    return " ".join(dict.fromkeys(kept + extra)), True


def query_groups(query):
    """One set of index tokens per thing the question asks about: a concept in all its spellings, or a plain word.
    Used to rank by how many of the asked-about things a notice covers, whatever its script (see server.rank)."""
    tokens = WORD.findall(_nfc(query).translate(BN_TO_ASCII))
    groups = []
    for t in _join_digits(tokens):
        if t in DAY_WORDS:
            t = str(DAY_WORDS[t])
        if t in STOPWORDS:
            continue
        c = _concept(t)
        group = set(tok_stem(CONCEPTS[c] if c is not None else t))
        if group and group not in groups:
            groups.append(group)
    return groups
