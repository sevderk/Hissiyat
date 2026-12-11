"""Clustering and agreement shared by the research and local explorer."""

SEED = 42
NMF_MAX_ITER = 500
KMEANS_MAX_ITER = 300
NEGATIONS = frozenset({
    "cannot", "neither", "never", "no", "nobody", "none", "noone",
    "nor", "not", "nothing", "nowhere", "without",
})
TURKISH_NEGATIONS = frozenset({
    "değil", "degil", "yok", "hiç", "hic", "asla", "olmaz", "olmadı", "olmadi",
})
ENGLISH_FILLER_STOP_WORDS = frozenset({
    "people", "not", "said", "just", "like", "think", "know", "would", "could", "should",
    "really", "actually", "thing", "things", "going", "also", "even", "still", "much", "well",
    "good", "make", "want", "back", "look", "right", "time", "says", "told", "one", "get",
    "got", "see", "way", "been", "more", "most", "some", "very", "dont", "didnt", "cant",
    "wont", "doesnt", "isnt", "arent", "thats", "hes", "shes", "theyre", "youre", "ive",
    "lot", "pretty", "kind", "sort", "maybe", "probably", "definitely", "literally", "basically",
    "ever", "every", "always", "never", "still", "already", "yet", "now", "today", "year", "years",
    "day", "days", "week", "weeks", "month", "months", "post", "posts", "comment", "comments",
    "use", "using", "used", "ask", "asked", "new", "don", "don't", "better", "need", "needed", "work", "lol",
    "http", "https", "www", "com", "org", "net", "html", "amp", "utm", "href",
})
TURKISH_STOP_WORDS = frozenset({
    "acaba", "ama", "ancak", "artık", "artik", "aslında", "aslinda", "az", "bana", "bazı", "bazi",
    "belki", "ben", "bende", "benden", "beni", "benim", "beri", "beş", "bile", "bin", "bir", "biraz",
    "birçok", "bircok", "biri", "birkaç", "birkac", "birşey", "birsey", "biz", "bizde", "bizden",
    "bize", "bizi", "bizim", "böyle", "boyle", "böylece", "bu", "buna", "bunda", "bundan", "bunlar",
    "bunları", "bunların", "bunu", "bunun", "burada", "bütün", "butun", "çoğu", "cogu", "çok", "cok",
    "çünkü", "cunku", "da", "daha", "dahi", "de", "defa", "diye", "dokuz", "dolayı", "dolayi",
    "dört", "eğer", "eger", "en", "fakat", "falan", "filan", "gibi", "göre", "gore", "hâlâ", "hala",
    "hangi", "hani", "hatta", "hem", "henüz", "henuz", "hep", "hepsi", "her", "herhangi", "herkes",
    "herkese", "herkesi", "için", "icin", "iki", "ile", "ilgili", "ise", "işte", "iste", "itibaren",
    "kadar", "karşın", "karsin", "kendi", "kendine", "kendini", "kendisi", "ki", "kim", "kime",
    "kimi", "kimin", "kimse", "mı", "mi", "mu", "mü", "nasıl", "nasil", "ne", "neden", "nedenle",
    "nerde", "nerede", "nereye", "neyse", "niçin", "nicin", "niye", "o", "olan", "olarak", "oldu",
    "olduğu", "oldugu", "olduk", "olduğunu", "olmak", "olmasa", "olmuş", "olmus", "olsa", "olsun",
    "olur", "olursa", "oluyor", "on", "ona", "onda", "ondan", "onlar", "onlara", "onlardan",
    "onları", "onların", "onu", "onun", "orada", "oysa", "oysaki", "öbür", "önce", "once", "ötürü",
    "öyle", "oyle", "pek", "rağmen", "ragmen", "sadece", "sanki", "sekiz", "sen", "sende", "senden",
    "seni", "senin", "siz", "sizde", "sizden", "size", "sizi", "sizin", "sonra", "şayet", "şey",
    "sey", "şeyden", "şeyi", "şeyler", "şimdi", "simdi", "şöyle", "şu", "su", "şuna", "şunda",
    "şundan", "şunlar", "şunu", "tabi", "tam", "tüm", "tum", "tümü", "üç", "üzere", "uzere", "var",
    "vardı", "vardi", "ve", "veya", "ya", "yani", "yapılan", "yapilan", "yapmak", "yedi", "yerine",
    "yine", "yoksa", "zaten", "zira", "gün", "gun", "yıl", "yil", "zaman", "kadar", "diğer", "diger",
    "ayrıca", "ayrica", "şekilde", "sekilde", "birlikte", "bugün", "bugun", "dün", "dun", "yarın",
    "yarin", "büyük", "buyuk", "küçük", "kucuk", "yeni", "eski", "ilk", "son", "fazla", "etmek",
    "edilen", "olarak", "olup", "üzerinde", "uzerinde", "hakkında", "hakkinda", "tarafından",
    "tarafindan", "göre", "gore", "karşı", "karsi", "içinde", "icinde", "dışında", "disinda",
    "sonrası", "sonrasi", "sonrasında", "sonrasinda", "ilişkin", "iliskin", "dair", "konusunda",
    "formasıyla", "formasiyla", "futbolunun", "yılına", "yilina", "takımın", "takimin",
    "yaptı", "yapti", "açıkladı", "acikladi", "belirtti", "dedi", "söyledi", "soyledi",
    "http", "https", "www", "com", "org", "net", "html", "amp", "utm", "href",
})


def combined_stop_words() -> list[str]:
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    return sorted(
        (ENGLISH_STOP_WORDS - NEGATIONS)
        | ENGLISH_FILLER_STOP_WORDS
        | (TURKISH_STOP_WORDS - TURKISH_NEGATIONS)
    )


def fit_tfidf(texts, *, max_features=None, ngram_range=(1, 1), bilingual=True):
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

    stops = combined_stop_words() if bilingual else sorted(ENGLISH_STOP_WORDS - NEGATIONS)
    vectorizer = TfidfVectorizer(
        token_pattern=r"(?u)\b[^\W\d_]+(?:'[^\W\d_]+)?\b",
        stop_words=stops,
        max_features=max_features,
        ngram_range=ngram_range,
    )
    matrix = vectorizer.fit_transform(texts)
    return matrix, vectorizer.get_feature_names_out()


def fit_nmf(matrix, topic_count, *, seed=SEED, init="nndsvda"):
    import numpy as np
    from sklearn.decomposition import NMF

    model = NMF(n_components=topic_count, init=init, random_state=seed, max_iter=NMF_MAX_ITER)
    scores = model.fit_transform(matrix)
    labels = scores.argmax(axis=1)
    labels[np.isclose(scores.sum(axis=1), 0)] = -1
    return labels, model.components_, model.n_iter_


def fit_kmeans(embeddings, topic_count):
    from sklearn.cluster import KMeans

    model = KMeans(
        n_clusters=topic_count, random_state=SEED, n_init=20,
        init="k-means++", max_iter=KMEANS_MAX_ITER, tol=1e-4, algorithm="lloyd",
    )
    labels = model.fit_predict(embeddings)
    return labels, model.n_iter_


def grouping_agreement(left, right):
    from sklearn.metrics import adjusted_rand_score

    valid = (left >= 0) & (right >= 0)
    common = int(valid.sum())
    ari = None
    if common >= 3 and len(set(left[valid])) >= 2 and len(set(right[valid])) >= 2:
        ari = round(float(adjusted_rand_score(left[valid], right[valid])), 4)
    return {"ari": ari, "common_assigned": common}
