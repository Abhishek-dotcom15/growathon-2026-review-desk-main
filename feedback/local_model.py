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
        self.postings = {lang: {} for lang in ('en', 'es')}
        for index, (row, vector) in enumerate(self.examples):
            terms = self.postings[row['language']]
            for term, weight in vector.items():
                terms.setdefault(term, []).append((index, weight))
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
        scores = Counter()
        for term, weight in query.items():
            for index, sample_weight in self.postings[language].get(term, ()):
                scores[index] += weight * sample_weight
        if not scores:
            return 'other', 'neutral', 0
        best = sorted(scores, key=lambda i: (-scores[i], i))[:3]
        nearest = [(scores[i], self.examples[i][0]) for i in best]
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
        english += len(tokens & {'i', 'my', 'the', 'did', 'with', 'they', 'this', 'that', 'its', 'for', 'from', 'would', 'should', 'too', 'than', 'but', 'was', 'were'})
        spanish += len(tokens & {'el', 'la', 'las', 'los', 'una', 'muy', 'pero', 'que', 'con', 'fue', 'para', 'mas', 'sin', 'por', 'mi'})
        if not max(english, spanish):
            # Common short standalone opinions may lack a training word.
            if re.search(r"\b(good|bad|excellent|great|awesome|awful|fantastic|brilliant|superb|wonderful|poor|dreadful|amazing|disappointing|outstanding|appalling|mediocre|flawless|unusable|inexpensive|incredible|perfect)\b", value):
                return "en"
            if re.search(r"\b(pesim[oa]|magnific[oa]|maravillos[oa]|malisim[oa]|buenisim[oa]|estupend[oa]|fenomenal|increible)\b", value):
                return "es"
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

# Domain aliases extend the seven operational categories used by the report.
# Strong transaction cues handle phrases in which two topics share a word,
# such as a payment page that will not load or a second card payment.
ALIASES = [(code, pattern(expr)) for code, expr in (
    ('returns_refunds', r'credit(?:ed)? (?:back|to my)|store credit|send (?:it|this) back|sent (?:it|this) back|replacement|warranty|credit note|reintegro|cambio|garantia|devolver|devolv\w*'),
    ('checkout', r'payment|payments|place an order|placing (?:the|my|an) order|pay button|purchase screen|payment gateway|purchase button|checkout page|basket|carro de compra|al pagar|pantalla de pago|tramitar el pedido'),
    ('price_billing', r'amount|receipt|amount due|statement|deduct\w*|debited|discount|coupon|promo code|total|value for money|value|surcharge|tariff|impuesto|descuento|recibo|tarifa|importe|valor'),
    ('support', r'customer care|customer rep|after.sales|helpline|helpdesk|help desk|service|support ticket|chat|email|call(?:ed|ing)?|messages?|response|respond\w*|spoke|operator|contact\w*|asesor\w*|personal|ayuda|mensaje|correo|contest\w*'),
    ('packaging', r'packag(?:ing|ed)|parcel tape|tape|bubble wrap|bubblewrap|cushion\w*|wrapp\w*|container|padding|packing slip|protective sleeve|inside the box|relleno|proteccion|precinto|envolvi\w*'),
    ('delivery', r'parcel|postage|postman|package|carrier|driver|transit|doorstep|delivery window|drop.off|pick.up|collection|porch|arriv\w*|brought|left at|came|showed up|turned up|reached me|estimated date|paquete|transportista|repartidor|demoro|domicilio|recogida'),
    ('product', r'material|finish|design|craftsmanship|advertised|description|described|photo|picture|image|colour|color|scratch\w*|siz(?:e|es|ing)|mechanism|ceramic|cutlery|saucer|pan|dish|bowl|table|desk|sofa|shelf|drawer|knob|zipper|seam|socket|blender|battery|switch|motor|stitch\w*|advert|dimension|modelo|tamano|foto|descripcion|acabado|costura|talla|aparato|pieza'),
)]
HIGH_BILLING = pattern(r'(?:charged|billed|paid|debited|cobr\w*) (?:me |us |my card |the card |mi tarjeta )?(?:again|twice|double|extra|two times|dos veces|de mas)|extra fees?|duplicate (?:payment|charge)|double (?:payment|charge)|higher (?:total|price)|unrecognized (?:charge|transaction)|two charges|money taken|importe incorrecto')
CHECKOUT_FLOW = pattern(r'checkout|cart|basket|payment (?:page|form|screen|button|portal|step)|pay button|place (?:the|my|an) order|ordering page|completar (?:el pedido|la compra)|carrito|boton de pago')
BILLING_WORD = pattern(r'fees?|price|cost|total|charged|charge|invoice|billing')
PRODUCT_DEFECT = pattern(r'snapp\w*|crack\w*|scratch\w*|splinter\w*|fray\w*|leak\w*|shatter\w*|fell apart|stopped working|doesn.t (?:work|fit)|roto|rayad\w*|grieta|dejo de funcionar')
TIME_CUE = pattern(r'ahead of (?:the )?schedule|earlier than (?:promised|expected)|next day|same day|within (?:the )?(?:slot|window)|before the deadline|sooner than expected|antes de lo (?:esperado|previsto)|antes del plazo')
NEG_TIME = pattern(r'(?:after|past|beyond|missed) (?:the |its |my |our |their |a )?(?:promis\w*|due date|estimated|deadline|scheduled|window|estimate)|(?:later|longer) than (?:promised|expected|quoted|advertised)|took (?:forever|ages|too long)|took (?:a |several |over (?:a |two )?|three |two |many )?weeks? (?:to|longer)|waiting (?:for |over )?(?:days|weeks|months)|hasn.t (?:arrived|turned up)|still (?:missing|pending|waiting|not here|not arrived|hasn.t)|days? (?:behind|late)|fuera de plazo|despues del plazo|mas de lo (?:previsto|prometido)')
POS_CUE = pattern(r'speedy|timely|responsive|thoughtful|attentive|courteous|kind|patient|professional|reliable|efficient|seamless|effortless|flawless|immaculate|pristine|worth(?:while)?|delight\w*|satisf\w*|pleas(?:ed|ant)|glad|brilliant|outstanding|comfortable|comfy|attractive|elegant|neat|snug|safe(?:ly)?|reinforced|generous|spot on|first try|at the first attempt|as (?:promised|described|advertised|pictured|expected)|exact(?:ly)? (?:as|what)|right away|in (?:a |just )?minutes?|would (?:repurchase|buy again)|will (?:buy|shop|order) (?:here )?again|buena relacion|tal (?:y )?como|sin complicaciones|en minutos|agradable|content\w*|satisfech\w*|eficiente|atent\w*|profesional|rapidez|repetiria|impecable|merece la pena')
NEG_CUE = pattern(r'unaccept\w*|mediocre|subpar|waste|worse|ugly|mess\w*|miserable|cheaply|mislead\w*|misrepresent\w*|inconsist\w*|unreliable|unclear|confus\w*|hassle|hassles|difficult|difficulties|complicated|unusable|inconvenient|unresponsive|unanswered|unresolved|useless|uncomfortable|rip(?:ped|s)?|scuff\w*|peel\w*|unstick\w*|wobbl\w*|snap(?:s|ped)?|jam(?:s|med)?|disconnect\w*|cancel\w* without|empty (?:box|screen)|loop\w*|hung|hangs|timed out|timeout|blank screen|spinning|kept (?:resetting|refreshing|spinning|disconnecting|clearing)|emptied itself|rejected|denied|excessive|ridiculous|steep|inflated|pricey|silent|silence|unprotected|open on arrival|barely (?:held|lasted)|nothing like|different (?:from|than) (?:the |its )?(?:picture|description|listing)|too (?:small|large|big|tight|loose|high|thin)|broken promise|sin respuesta|rechaz\w*|sin resolver|carisimo|confus\w*|dificil|incomodo|endeble|rayad\w*|carencia|inservible|no coincide|desgast\w*|no sirve|no funciona')
DENIED_SERVICE = pattern(r'(?:no|never (?:got|received|heard)|still no|without (?:any|a)) (?:an? )?(?:reply|response|answer|refund|money back|update|help|tracking updates?)|nobody (?:got back|answered|responded)|no (?:one|agent) (?:answered|responded|replied)|not (?:yet )?(?:received|refunded|delivered)|never (?:showed up|turned up|came|showed|appeared|got back|responded)|hasn.t (?:replied|responded|been refunded)|no (?:me )?(?:respondieron|llegaba|recibi|ayudaron)|nadie (?:contesto|me ayudo)')
EXPLICIT_BLOCK = pattern(r'never (?:managed|able) to|(?:couldn.t|could not) (?:complete|submit|place|order|pay|use)|wouldn.t (?:accept|let)|would not (?:accept|let)|kept (?:me|us) from|blocked (?:me|us|checkout)|no way to|never got past|no (?:me |nos )?(?:permitio|permitia|dejo|deja)|no logre')
FAVORABLE = pattern(r'(?:not|never|wasn.t|isn.t|weren.t|didn.t) (?:at all |too |very )?(?:bad|late|slow|expensive|difficult|confusing|rude|damaged|break|leak|fail|crash|freeze)|not (?:a )?(?:hassle|problem)|not disappointed|without (?:a |any )?(?:hitch|damage|difficulty|defect|hassle|errors?)|no (?:extra fees?|hidden (?:costs?|fees?|charges?)|damage|scratches|trouble|breakage)|no (?:estaba |fue |es )?(?:mal[oa]|dificil|lent[oa]|car[oa]|tarde)|sin (?:danos|fallos|dificultad|costes extra)')
UNFAVORABLE = pattern(r'(?:not|isn.t|wasn.t|weren.t|never|hardly|far from) (?:as |very |particularly |nearly |even )?(?:what (?:i|we) expected|worth|satisf\w*|pleased|impress\w*|comfortable|helpful|reliable|straightforward|smooth|accurate|friendly|good|great|on time|working|usable|secure|as (?:advertised|described|promised))|no (?:tan |muy )?(?:bueno|rapido|recomendable)|does(?:n.t| not) (?:work|fit|match|look like)|would(?:n.t| not) (?:recommend|buy|order)|not recommend\w*')
FACTUAL = pattern(r'ordered|purchased|bought|placed|selected|picked|contains?|includes?|consists|listed|shows?|states?|weighs?|measures?|holds?|dimensions?|tracking number|order number|placed on|on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|in (?:blue|red|green|black|white)|came in|compre|pedi|elegi|incluye|indica|mide|pesa|de color|numero de pedido')
MONEY_EVENT = pattern(r'(?:debit|transact|charge|payment|withdrawal|pago|abono)\w*\b[^.!?;]{0,32}\b(?:twice|double|duplicat\w*|unexpected|unexpect\w*|dos veces|duplicad\w*)|taken (?:twice|again)|charged for .{1,30}never (?:bought|ordered)')
SERVICE_ROLE = pattern(r'advis(?:er|or)|technician|employee|asistente|operador|agente de chat')
ADDITIONAL_TOPIC = [('support', SERVICE_ROLE), ('packaging', pattern(r'bolsa|bolsita|bolso protector|almohadilla')),
                    ('checkout', pattern(r'pay|paying|pago|pagar|compra en linea|completar la compra|purchase page|order form'))]
WORKFLOW_PROBLEM = pattern(r'(?:keeps?|kept) (?:sending|returning|kicking|redirecting|resetting)|(?:can.t|unable to) proceed|without (?:telling|warning|informing)|without (?:my|our) (?:knowledge|permission)|still (?:not|has(?:n.t| not)) (?:appeared|come|shown)|no (?:he|hemos) recibido|no es de la calidad|doesn.t live up|let(?:down| me down)|not up to|in pieces|short of (?:the |my |our )?expectations|no padding|fallen off|not enough protection|not worth|nunca aparecio|sin avisar|sin que me|todavia no|no protegia')
WORKFLOW_SUCCESS = pattern(r'(?:took|in|within) (?:just |only |a few )?(?:seconds|minutes)|precio (?:era |fue |es )?justo|merece la pena|exceeded (?:my|our) expectations|holds up|held up|no faltaba nada|before (?:the |its )?(?:due date|estimate)|on schedule|well worth')
RESOLUTION = pattern(r'helped (?:me|us)|put (?:it|things) right|made (?:it|things) right|sorted (?:it|this|that|everything) out|got (?:it|things) fixed|problem (?:fixed|solved)|issue (?:fixed|solved)|went (?:the extra mile|above and beyond)|couldn.t be (?:happier|better)|can(?:not|.t) (?:recommend|praise) .{1,36}enough|(?:cannot|can.t) wait to|did(?:n.t| not) cost (?:me |us )?a (?:penny|cent)|en la fecha (?:prevista|prometida)|resolvi[oa] (?:la duda|mi problema)|me atendieron|me solucion\w*')
NEGATED_RESOLUTION = pattern(r'never helped|(?:did not|didn.t|never) (?:sort|help|resolve|fix|answer|send|turn up)|not (?:sorted|resolved|fixed|answered)|unsolved|sin solucionar')
TRANSACTION_FACT = pattern(r'(?:chose|selected|paid for|booked|elegi) (?:the |a |an )?(?:express|fast|rapid|next.day|same.day) (?:delivery|shipping|envio)')
DESCRIPTION = pattern(r'lists?|can be|takes? \d+|used|ordered|order(?:ed)? (?:id|ref\w*|number)|reference|says?|marked|states?|measur\w*|came with|ships? (?:on|from|to)|scheduled|printed|consists|medium|small|large|ceramic|wooden|metal|plastic|cotton|dimensions?|kg|grams?|inches|litres?|lunes|martes|miercoles|jueves|viernes|sabado|domingo|contaba|lleva|aparece|indicaba|figura|modelo|medida|contiene|elegido')
MISSING_SUPPLY = pattern(r'never sent|no [^.]{0,14}(?:label|tracking number|padding|confirmation)|not (?:included|enclosed)|only got (?:one|half)|sin (?:relleno|etiqueta|proteccion)|never turned up|waited (?:over |more than )?\d+ (?:minutes|hours|days) for|hard to (?:use|finish|open|order|find)|it was hard|was hard|wrong (?:colour|color|size)|not the (?:size|colo[u]?r|same)')
ORDER_SPEC = pattern(r'(?:wrong|different) (?:size|colo[u]?r|model)|size (?:incorrect|wrong)|not the (?:same |right )?(?:size|colo[u]?r)|talla incorrecta')
EXTRA_PRAISE = pattern(r'awesome|amazing|incredible|inexpensive|commendable|ace|magnific[oa]|maravillos[oa]|buenisim[oa]|fenomenal|increible')
EXTRA_CRITICISM = pattern(r'dreadful|appalling|unbearable|substandard|pathetic|malisim[oa]|lamentable')
BREAK = re.compile(r"(?<!\d)[.!?;\n]+|[.!?;\n]+(?!\d)|\s+[—–]\s+|(?:,?\s+)(?:but|however|although|whereas|yet|except that|and|pero|aunque|sin embargo|mientras que|y)\s+|,\s+", re.I)


def aspect_of(value):
    if HIGH_BILLING.search(value) or MONEY_EVENT.search(value):
        return 'price_billing'
    direct = next((code for code, expression in ASPECTS if expression.search(value)), None)
    alias = next((code for code, expression in ALIASES if expression.search(value)), None)
    if not direct and not alias:
        alias = next((code for code, expression in ADDITIONAL_TOPIC if expression.search(value)), None)
    # Recognize a named workflow even when the reviewer also names the item.
    if direct == 'returns_refunds':
        return direct
    if ORDER_SPEC.search(value):
        return 'product'
    if direct == 'price_billing' and CHECKOUT_FLOW.search(value):
        return direct if BILLING_WORD.search(value) else 'checkout'
    if alias in ('returns_refunds', 'checkout', 'price_billing', 'support') and direct in (None, 'product', 'delivery'):
        return alias
    if direct == 'delivery' and PRODUCT_DEFECT.search(value) and any(regex.search(value) for code, regex in ASPECTS + ALIASES if code == 'product'):
        return 'product'
    return direct or alias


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
    category = aspect_of(value)
    blocked = bool(BLOCKED.search(value) or EXPLICIT_BLOCK.search(value))
    if TRANSACTION_FACT.search(value) and len(value.split()) <= 7:
        return category, None, False
    if NEGATED_RESOLUTION.search(value):
        polarity = 'negative'
    elif FAVORABLE_NEGATION.search(value) or FAVORABLE.search(value) or RESOLUTION.search(value):
        polarity = "positive"
    elif (blocked or DENIED_SERVICE.search(value) or UNFAVORABLE.search(value) or NEGATED_BENEFIT.search(value)
          or NEG_TIME.search(value) or NEGATIVE.search(value) or NEG_CUE.search(value) or PRODUCT_DEFECT.search(value)
          or WORKFLOW_PROBLEM.search(value) or MISSING_SUPPLY.search(value) or EXTRA_CRITICISM.search(value)):
        polarity = "negative"
    elif POSITIVE.search(value) or POS_CUE.search(value) or TIME_CUE.search(value) or WORKFLOW_SUCCESS.search(value) or EXTRA_PRAISE.search(value):
        polarity = "positive"
    else:
        polarity = None
    # Consult the trained neighbors only for decisions the explicit rules left open.
    if category is None or polarity is None:
        inferred_category, inferred_polarity, similarity = model.nearest(value, language)
        if category is None and similarity >= .40 and inferred_category != "other":
            category = inferred_category
        if (polarity is None and similarity >= .58 and inferred_polarity != "neutral"
                and not FACTUAL.search(value) and not DESCRIPTION.search(value)):
            polarity = inferred_polarity
    return category, polarity, blocked


class LocalProvider:
    meta = {"provider": "local", "model": "shop-review-knn-en-es-2",
            "version": "review-en-es-1/schema-1/taxonomy-1/redaction-1/local-2"}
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
                if (prior and (category is None or re.match(r"^(?:was|were|it|is|too|they|did|didn.t|kept|never|still|se|era|fue)\b", folded))
                        and not aspect_of(folded)):
                    category, prior_start = prior
                    quote = text[prior_start:end]
                observations.append({"category": category or "other", "polarity": polarity,
                                     "quote": quote, "blocked": blocked and polarity == "negative"})
            if category:
                prior = category, start
        if observations:
            result.update(outcome="opinions", observations=observations, reason_code=None)
        elif FACT.search(value) or FACTUAL.search(value) or DESCRIPTION.search(value) or text.strip().endswith("?"):
            result.update(outcome="neutral", reason_code=None)
        return result
