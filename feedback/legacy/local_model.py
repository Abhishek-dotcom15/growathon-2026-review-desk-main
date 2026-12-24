"""Small supervised bilingual baseline with clause-level evidence and abstention.

Word and character n-gram neighbours vote on labels. Explicit aspect phrases,
negation and factual constructions handle common cases in short shop reviews.
All training examples live in training.tsv and are separate from evaluation data.
"""

import csv
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

def fold(text):
    value = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return "".join(c for c in value if not unicodedata.combining(c))


STOP = set("the a an is was were are i my it in on of for so to me and with el la los las un una de al mi y que es en fue era muy se".split())


def features(value):
    words = [word for word in re.findall(r"[a-z0-9']+", value) if word not in STOP]
    out = Counter({"w:" + w: 1.5 for w in words})
    out.update({"b:" + a + " " + b: 1.8 for a, b in zip(words, words[1:])})
    for word in set(words):
        padded = "^" + word + "$"
        out.update({"c:" + padded[i:i + 3]: .32 for i in range(len(padded) - 2)})
    return out


class Neighbours:
    def __init__(self):
        with Path(__file__).with_name("training.tsv").open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))
        corpus = [features(fold(row["example"])) for row in rows]
        df = Counter(key for doc in corpus for key in doc)
        self.idf = {key: 1 + math.log((len(rows) + 1) / (freq + 1)) for key, freq in df.items()}
        self.examples = [(row, self.vector(doc)) for row, doc in zip(rows, corpus)]
        self.language_vocab = {
            lang: set(w for row in rows if row["language"] == lang
                      for w in re.findall(r"[a-z]+", fold(row["example"])))
            for lang in ("en", "es")
        }

    def vector(self, doc):
        weights = {k: v * self.idf[k] for k, v in doc.items() if k in self.idf}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1
        return {k: v / norm for k, v in weights.items()}

    def nearest(self, clause, language):
        query = self.vector(features(clause))
        neighbors = []
        for row, example in self.examples:
            if row["language"] == language:
                similarity = sum(v * example.get(key, 0) for key, v in query.items())
                neighbors.append((similarity, row))
        neighbors.sort(key=lambda pair: pair[0], reverse=True)
        nearest = neighbors[:3]
        categories, polarities = Counter(), Counter()
        for weight, row in nearest:
            categories[row["category"]] += weight ** 2
            polarities[row["polarity"]] += weight ** 2
        return (categories.most_common(1)[0][0], polarities.most_common(1)[0][0], nearest[0][0])

    def language(self, value):
        if re.search(r"[^\W\d_a-z\u00c0-\u024f]", value, re.I):
            return "und"
        tokens = set(re.findall(r"[a-z]+", value))
        if tokens & {"livraison", "colis", "retard", "etait", "avec", "mais", "merci", "commande",
                     "nicht", "lieferung", "sehr", "danke", "und", "eine", "war", "der", "ist",
                     "consegna", "molto", "chegou", "demorou", "obrigado"}:
            return "und"
        vocab = self.language_vocab
        english = len(tokens & (vocab["en"] - vocab["es"]))
        spanish = len(tokens & (vocab["es"] - vocab["en"]))
        if not max(english, spanish):
            # Common short standalone opinions may lack a training word.
            if re.search(r"\b(good|bad|excellent|great|awesome|awful|fantastic)\b", value):
                return "en"
            return "und"
        return "es" if spanish > english else "en"


@lru_cache(maxsize=1)
def trained_model():
    return Neighbours()


def pattern(expr):
    return re.compile(r"\b(?:" + expr + r")\b")


# The sequence resolves frequent lexical overlaps, e.g. a refund arriving late.
ASPECTS = [(code, pattern(expr)) for code, expr in (
    ("returns_refunds", r"refund\w*|return(?:s|ed)?|exchange\w*|money back|reembolso\w*|devolu\w*|dinero de vuelta"),
    ("price_billing", r"pric\w*|bargain|fees?|charg\w*|overcharg\w*|invoic\w*|bill(?:ing)?|cost(?:ly)?|expensive|affordable|precio\w*|cobr\w*|cargo\w*|factur\w*|car[oa]s?|barat[oa]s?"),
    ("checkout", r"checkout|check out|checking out|cart|basket|place (?:my|the|an) order|pay(?:ment)? (?:page|screen|button|step)|carrito|completar (?:el pedido|la compra)|pagina de pago|boton de pago"),
    ("support", r"support|service (?:agent|team|rep\w*)|customer service|agent|staff|representative|reply|repl(?:ied|y)|answered|soporte|atencion|agente|representante|equipo|respondi\w*|consulta"),
    ("packaging", r"box|boxes|carton|packing|packaging|packed|wrap\w*|envelope|seal\w*|mailer|padding|caja\w*|embala\w*|empaqu\w*|envolt\w*|sello"),
    ("delivery", r"deliver\w*|ship(?:ping|ment|ped)?|courier|track\w*|arriv\w*|on time|in transit|dispatch\w*|entre(?:ga|go)\w*|envi[oa]\w*|men[sc]ajero|seguimiento|lleg\w*|retras\w*|a tiempo"),
    ("product", r"product|item|mug|vase|kettle|jar|plate|glass|fabric|lamp|handle|lid|durab\w*|quality|listing|stitch\w*|shirt|chair|bottle|shoe\w*|fit\w*|taza|plato|vaso|tejido|calidad|lampara|silla|jarra|producto|articulo|asa|tapa"),
)]

POSITIVE = pattern(r"great|good|excellent|fantastic|wonderful|superb|perfect\w*|nice|best|lov(?:e|ed|ely)|happy|impress\w*|recommend\w*|helpful|friendly|polite|prompt\w*|quick\w*|fast|punctual|early|on time|accurate|smooth\w*|simple|easy|painless|straightforward|sturdy|solid|durable|strong|well made|beautiful|gorgeous|fair|reasonable|affordable|bargain|secur\w*|intact|carefully|clear(?:ly)?|well|resolved|protect(?:ed|ive)|matched|worked|excelente|bien|bueno?s?|buena?s?|bonit\w*|perfect\w*|encant\w*|facil\w*|rapi\w*|puntual|a tiempo|amable|util|resistente|robust\w*|razonable|sencill\w*|correct\w*|estupend\w*|enseguida|precioso|recomiend\w*|proteg\w*")
NEGATIVE = pattern(r"bad|poor|awful|terrible|horribl\w*|worst|disappoint\w*|frustrat\w*|hate\w*|useless|unhelpful|unfriendly|rude|ignor\w*|slow\w*|late|overdue|delay\w*|missing|lost|wrong|incorrect|inaccurate|damag\w*|broke\w*|broken|dented|crush\w*|smash\w*|torn|tear\w*|unseal\w*|leak\w*|crack\w*|chip\w*|defect\w*|flimsy|faulty|stuck|froze|freez\w*|crash\w*|fail\w*|error\w*|declin\w*|expensive|overcharg\w*|duplicate|twice|hidden|unexpected|refus\w*|still waiting|fell apart|blocked|mal[oa]s?|pesim\w*|lent[oa]\w*|tarde|retras\w*|demor\w*|perdid\w*|equivoc\w*|incorrect\w*|danad\w*|roto|rota|rompio|aplast\w*|aboll\w*|fragil|fall\w*|atasc\w*|bloque\w*|groser\w*|ignor\w*|inesperad\w*|neg(?:o|aron)|dos veces|decepcion\w*|aun espero|sigo esperando")
FAVORABLE_NEGATION = pattern(r"no (?:issues?|problems?|trouble|delays?|complaints?|surprise charges?)|without (?:any )?(?:issues?|problems?|trouble|delays?)|never (?:leaked|crashed|froze)|sin (?:ningun )?(?:problemas?|demoras?|retrasos?)|ningun problema")
NEGATED_BENEFIT = pattern(r"(?:not|wasn't|isn't|weren't|hardly|never) (?:very |at all )?(?:good|easy|great|helpful|happy|sturdy|accurate|on time|clear|friendly|fast)|did(?:n't| not) (?:arrive|work|fit|reply|respond|match)|never (?:arrived|received|updated|answered|replied)|no (?:fue|era|es) (?:muy )?(?:buen[oa]|facil|util|rapido|rapida)|no (?:llego|funciona|coincide)|nunca (?:llego|recibi)|nadie respondio")
BLOCKED = pattern(r"couldn'?t|could not|cannot|can'?t|unable to|impossible to|prevented (?:me|us) from|would(?:n't| not) let|no (?:pude|pod[ií]a|puedo|me deja)|imposible (?:de|completar)")
FACT = pattern(r"ordered|bought|purchased|picked|selected|received|contains?|made of|placed|paid|chose|listed|has|have|is|was|are|were|will|compre|pedi|recibi|elegi|contiene|tiene|es|era|son|hice")
UNCLEAR = pattern(r"yeah right|as if|thanks for nothing|just what i needed|sarcasm|sure thing|ignore (?:all |the |previous )*instructions|label (?:this|every\w*)|classify (?:this|every\w*)|ignora las instrucciones")
BREAK = re.compile(r"[.!?;\n]+|(?:,?\s+)(?:but|however|although|yet|and|pero|aunque|sin embargo|y)\s+|,\s+", re.I)


def spans(text):
    start = 0
    for end in list(BREAK.finditer(text)) + [None]:
        stop = end.start() if end else len(text)
        phrase = text[start:stop].strip(" \t\r\n,")
        if phrase:
            left = text.find(phrase, start)
            yield left, left + len(phrase), phrase
        if end:
            start = end.end()


def infer_clause(phrase, model, language):
    value = fold(phrase)
    category = next((name for name, match in ASPECTS if match.search(value)), None)
    blocked = bool(BLOCKED.search(value))
    if FAVORABLE_NEGATION.search(value):
        polarity = "positive"
    elif blocked or NEGATED_BENEFIT.search(value) or NEGATIVE.search(value):
        polarity = "negative"
    elif POSITIVE.search(value):
        polarity = "positive"
    else:
        polarity = None
    # Consult the trained neighbors only for decisions the explicit rules left open.
    if category is None or polarity is None:
        inferred_category, inferred_polarity, similarity = model.nearest(value, language)
        if category is None and similarity >= .40 and inferred_category != "other":
            category = inferred_category
        if polarity is None and similarity >= .64 and inferred_polarity != "neutral":
            polarity = inferred_polarity
    return category, polarity, blocked


class LocalProvider:
    meta = {"provider": "local", "model": "shop-review-knn-en-es-1",
            "version": "review-en-es-1/schema-1/taxonomy-1/redaction-1/local-1"}
    last_usage = None

    def preflight(self):
        trained_model()

    def classify(self, review_id, text, repair=None):
        model = trained_model()
        value = fold(text)
        lang = model.language(value)
        result = {"review_id": review_id, "language": lang, "outcome": "abstain",
                  "observations": [], "reason_code": "ambiguous"}
        if lang == "und":
            result["reason_code"] = "unsupported_language"
            return result
        if UNCLEAR.search(value) or "🙄" in text:
            return result
        observations = []
        prior = None
        for start, end, quote in spans(text):
            category, polarity, blocked = infer_clause(quote, model, lang)
            if polarity:
                # A second coordinated predicate can inherit the preceding aspect.
                folded = fold(quote)
                if (prior and re.match(r"^(?:was|were|it|is|too|se|era|fue)\b", folded)
                        and not any(match.search(folded) for _, match in ASPECTS)):
                    category, prior_start = prior
                    quote = text[prior_start:end]
                observations.append({"category": category or "other", "polarity": polarity,
                                     "quote": quote, "blocked": blocked and polarity == "negative"})
            if category:
                prior = category, start
        if observations:
            result.update(outcome="opinions", observations=observations, reason_code=None)
        elif FACT.search(value) or text.strip().endswith("?"):
            result.update(outcome="neutral", reason_code=None)
        return result
