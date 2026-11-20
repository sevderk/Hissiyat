"""Build the permitted clauses for a local model's research paragraph."""

from dataclasses import dataclass
from datetime import date

from app.core.polis import SOURCE as POLIS_SOURCE
from app.core.research_evidence import EvidenceFact, EvidencePackage


@dataclass(frozen=True)
class Clause:
    fact: EvidenceFact
    choices: tuple[str, ...]


def _date(value: str, tr: bool) -> str:
    day = date.fromisoformat(value)
    months = ('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')
    return f'{day.day} {months[day.month - 1]} {day.year}' if tr else f'{day:%B} {day.day}, {day.year}'


def _polis(votes, boundary, tr):
    a, d, p, total = (votes.values[key] for key in ('agree', 'disagree', 'pass', 'responses'))
    # These phrasings refer to the one reconciled statement in the 2019 case.
    return {
        'answer': Clause(votes, (
            'Bu arşivde, daha iyi bir seçenek bulunana kadar zararlı kontrolünde zehir kullanımını gerekli gören ifadeye katılanlar çoğunluktaydı.',
            'Daha iyi bir seçenek bulunana kadar zararlı kontrolünde zehir kullanımını gerekli gören ifadede en yaygın yanıt katılmaydı.',
        ) if tr else (
            'Most recorded responses agreed with the statement that poison was necessary for pest control until a better option was available.',
            'Agreement was the most common response to the statement, which described poison as necessary for pest control until a better option was available.',
        )),
        'evidence': Clause(votes, (
            f'Kayda geçen {total} yanıtın {a} tanesi katılma, {d} tanesi katılmama, {p} tanesi pas yönündeydi.',
            f'Toplam {total} yanıtta {a} katılma, {d} katılmama ve {p} pas kaydedildi.',
        ) if tr else (
            f'Of the {total} recorded responses, {a} agreed, {d} disagreed and {p} passed.',
            f'The {total} recorded responses included {a} agrees, {d} disagrees and {p} passes.',
        )),
        'contrast': Clause(votes, (
            'Bu dağılım bir çoğunluk gösteriyor, fakat yanıtların tamamı aynı yönde değildi ve pas ayrı bir yanıt türüydü.',
            'Katılmayanların ve pas geçenlerin varlığı, çoğunluk yanıtının tek görüş olmadığına işaret ediyor.',
        ) if tr else (
            'The majority was clear, but some respondents disagreed and a pass was a separate response.',
            'The disagreement and passes show that the majority response was not unanimous.',
        )),
        'limit': Clause(boundary, (
            'Gönüllü katılıma dayanan bu tarihsel sonuç, insanların bu oyları neden verdiğini ya da daha geniş bir grubun görüşünü açıklamıyor.',
            'Sonuç yalnızca tarihsel oturumda kayda geçen yanıtları gösteriyor. Oy gerekçeleri ve daha geniş kitlenin görüşleri bilinmiyor.',
        ) if tr else (
            'This historical record reflects self-selected participants and cannot establish why they voted or what a wider group thought.',
            'The votes describe one historical exercise, with no evidence about voting motives or the views of a wider population.',
        )),
    }


def _csv(facts, tr):
    coverage, extremes, change, boundary = (facts[key] for key in ('csv_coverage', 'csv_extremes', 'csv_change', 'csv_limits'))
    numbers = change.values
    end_to_end = numbers['change']

    def number(value):
        printed = format(value, '.12g')
        return printed.replace('.', ',') if tr else printed

    start, end, delta = (number(value) for value in (numbers['first'], numbers['last'], abs(end_to_end)))
    peak, trough = number(extremes.values['peak']), number(extremes.values['trough'])
    peak_day, trough_day = (_date(extremes.values[key], tr) for key in ('peak_date', 'trough_date'))
    peak_ties, trough_ties = (extremes.values[key] for key in ('peak_ties', 'trough_ties'))
    if tr:
        direction = 'yükseldi' if end_to_end > 0 else 'düştü' if end_to_end < 0 else 'değişmedi'
        magnitude = f'{delta} puanlık bir farkla ' if end_to_end else ''
        high = f'{peak_day} tarihinde ilk kez' if peak_ties > 1 else f'{peak_day} tarihinde'
        low = f'{trough_day} tarihinde ilk kez' if trough_ties > 1 else f'{trough_day} tarihinde'
        answer = (f'Göreli arama ilgisi ilk sayısal gözlemde {start}, son sayısal gözlemde {end} oldu. Endeks iki gözlem arasında {magnitude}{direction}.',
                  f'Bu dışa aktarımda arama ilgisi endeksi {start} ile başladı ve {end} ile bitti. İki gözlem arasındaki fark {delta} puandı.')
        shape = (f'Endeks {high} en yüksek değeri olan {peak} puana, {low} en düşük değeri olan {trough} puana ulaştı.',
                 f'Dönemin en yüksek değeri {peak} ({high}), en düşük değeri {trough} ({low}) olarak kaydedildi.')
        limit = ('Bu grafiğin 0–100 ölçeği göreli ilgiyi gösteriyor. Arama sayısı, yüzde veya değişimin nedeni bu ölçekten çıkarılamaz.',
                 'Endeks değerleri bu grafiğin 0–100 ölçeğine göreli. Bu değerlerle arama hacmi ölçülemez ve değişimin nedeni belirlenemez.')
    else:
        direction = 'rose' if end_to_end > 0 else 'fell' if end_to_end < 0 else 'was unchanged'
        magnitude = f' by {delta} points' if end_to_end else ''
        high = f'first on {peak_day}' if peak_ties > 1 else f'on {peak_day}'
        low = f'first on {trough_day}' if trough_ties > 1 else f'on {trough_day}'
        answer = (f'Relative search interest {direction}{magnitude} between the first numeric observation of {start} and the last of {end}.',
                  f'The index began at {start} and ended at {end} in the available numeric observations, a difference of {delta} points.')
        shape = (f'The index reached its highest value of {peak} {high} and its lowest of {trough} {low}.',
                 f'The observed extremes were a high of {peak} {high} and a low of {trough} {low}.')
        limit = ('These 0–100 values describe relative interest within this chart. Search counts, percentages and causes are outside its scope.',
                 'The index uses the chart’s own 0–100 scale, so it cannot establish search volumes or why interest changed.')
    observed, total = (coverage.values[key] for key in ('observed', 'observations'))
    completeness = (f'Grafikteki {total} dönemin {observed} tanesinde sayısal değer vardı.',
                    f'Bu karşılaştırma {total} dönem içindeki {observed} sayısal gözleme dayanıyor.') if tr else (
                    f'A numeric value was available for {observed} of the {total} periods.',
                    f'The chart covers {total} periods, with numeric readings for {observed} of them.')
    return {'answer': Clause(change, answer), 'extremes': Clause(extremes, shape), 'coverage': Clause(coverage, completeness),
            'limit': Clause(boundary, limit)}


def _discussion(package, facts, tr, labels):
    coverage, activity, boundary = (facts[key] for key in ('discussion_coverage', 'coverage', 'context'))
    posts, comments = (coverage.values[key] for key in ('analyzed_posts', 'analyzed_comments'))
    count = package.scope.analyzed_documents
    days = activity.values['active_days']
    start, end = (_date(activity.values[key], tr) for key in ('first', 'last'))
    clauses = {'answer': Clause(coverage, (
        f'Bu kurgusal tartışmada incelenen {count} metin, {posts} gönderi ve {comments} yorumdan oluşuyor.',
        f'Kurgusal örnekte {posts} gönderi ile {comments} yorum, toplam {count} metin olarak incelendi.',
    ) if tr else (
        f'This fictional discussion includes {count} analyzed texts, with {posts} posts and {comments} comments.',
        f'The simulation tracks {count} analyzed texts, comprising {posts} posts and {comments} comments.',
    )), 'activity': Clause(activity, (
        f'Örneklemdeki yayınlar {start} ile {end} arasında {days} farklı güne yayıldı.',
        f'Zaman çizelgesinde {start} ile {end} arasındaki {days} günde en az bir yayın yer aldı.',
    ) if tr else (
        f'The sample had publications on {days} distinct days between {start} and {end}.',
        f'Between {start} and {end}, the timeline records activity on {days} separate days.',
    ))}
    expressions = [fact for fact in package.facts if fact.metric == 'expression' and fact.values['label'] in labels]
    if expressions:
        # Give Qwen independent wording choices for two useful observations.
        for label in ('reported', 'information', 'guidance', 'support', 'problem', 'reason'):
            matches = [fact for fact in expressions if fact.values['label'] == label]
            if not matches:
                continue
            fact = matches[0]
            wording = labels[label][0 if tr else 1]
            n, total = fact.values['matched'], fact.denominator
            clauses[label] = Clause(fact, (
                f'İncelenen {total} metnin {n} tanesinde {wording} saptandı.',
                f'{total} metin içinde {n} metin {wording} örüntüsüyle eşleşti.',
            ) if tr else (
                f'The wording rules detected {wording} in {n} of the {total} analyzed texts.',
                f'Of the {total} analyzed texts, {n} contained {wording} that matched the rules.',
            ))
            if len(clauses) == 4:
                break
    clauses['limit'] = Clause(boundary, (
        'Bu kurgusal örnekteki kural eşleşmeleri dildeki işaretleri gösterir. Gerçek deneyimler, duygular veya bir grubun görüşü hakkında sonuç vermez.',
        'Bu küçük simülasyon bir tartışmanın nasıl incelenebileceğini gösteriyor. İfade örüntüleri gerçek deneyimleri veya toplumsal görüşü doğrulamaz.',
    ) if tr else (
        'This small simulation illustrates what wording rules can detect. Lived experiences, emotional states and group views remain unverified.',
        'These are patterns in fictional language, so they cannot verify anyone’s experiences or describe the views of a real group.',
    ))
    return clauses


def answer_clauses(package: EvidencePackage, language: str, labels) -> dict[str, Clause] | None:
    if package.status != 'exploratory':
        return None
    facts = {fact.metric: fact for fact in package.facts}
    tr = language == 'tr'
    source = (package.scope.source, package.scope.family, package.fictional)
    if source == ('polis', 'opinion_votes', False) and package.source_reference == POLIS_SOURCE and 'polis_limits' in facts:
        votes = [fact for fact in package.facts if fact.metric == 'polis_votes']
        if (len(votes) == 1 and votes[0].kind == 'observed' and votes[0].unit == 'responses' and votes[0].denominator == 315 and
                votes[0].values == {'statement': 92, 'agree': 224, 'disagree': 54, 'pass': 37, 'responses': 315}):
            return _polis(votes[0], facts['polis_limits'], tr)
    if source == ('google_trends_csv', 'search_interest', False) and {
            'csv_coverage', 'csv_extremes', 'csv_change', 'csv_limits'} <= facts.keys():
        return _csv(facts, tr)
    if (source == ('lemmy_fixture', 'discussion', True) and package.scope.geography == 'UNKNOWN'
            and package.source_reference is None and {'coverage', 'discussion_coverage', 'context'} <= facts.keys()):
        return _discussion(package, facts, tr, labels)
    return None
