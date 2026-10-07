"""Factual post-session notices, with no extra model invocation."""
import re

LANGUAGES = ('en', 'fr', 'de', 'lb')

_NOTICES = {
 'report_delivery': {
  'en': 'Some draft reports could not be generated or delivered. Available drafts remain accessible; the missing reports are recorded for follow-up.',
  'fr': 'Certains projets de rapports n’ont pas pu être générés ou livrés. Les projets disponibles restent accessibles ; les rapports manquants sont consignés pour suivi.',
  'de': 'Einige Berichtsentwürfe konnten nicht erstellt oder bereitgestellt werden. Verfügbare Entwürfe bleiben zugänglich; fehlende Berichte sind zur Nachverfolgung vermerkt.',
  'lb': 'E puer Rapportentwërf konnten net erstallt oder geliwwert ginn. Verfügbar Entwërf bleiwen zougänglech; feelend Rapporte si fir de Suivi festgehalen.',
 },
 'processing_failed': {
  'en': 'I could not finish processing your latest message because of a technical problem on our side. Nothing you sent has been lost, and we are looking into it. You do not need to resend anything. This message does not confirm that the requested work is complete.',
  'fr': 'Je n’ai pas pu terminer le traitement de votre dernier message en raison d’un problème technique de notre côté. Rien de ce que vous avez envoyé n’a été perdu et nous examinons la situation. Vous n’avez rien à renvoyer. Ce message ne confirme pas que le travail demandé est terminé.',
  'de': 'Ich konnte Ihre letzte Nachricht wegen eines technischen Problems auf unserer Seite nicht vollständig bearbeiten. Nichts von dem, was Sie gesendet haben, ist verloren gegangen, und wir kümmern uns darum. Sie müssen nichts erneut senden. Diese Nachricht bestätigt nicht, dass die angeforderte Arbeit abgeschlossen ist.',
  'lb': 'Ech konnt Är lescht Noriicht wéinst engem technesche Problem op eiser Säit net fäerdeg veraarbechten. Näischt vun deem, wat Dir geschéckt hutt, ass verluer, a mir kucken eis dat un. Dir musst näischt nach eng Kéier schécken. Dës Noriicht bestätegt net, datt déi gefrote Aarbecht ofgeschloss ass.',
 }}

# Correspondence markers only; amounts, identifiers and treatment are untouched.
# Shared words such as "merci" count for several languages, so the language
# with the most distinct markers wins and ties stay undecided.
_MARKERS = {
    'en': r'\b(hello|hi|dear|thanks|thank you|please|regards|attached|invoices?)\b',
    'fr': r'\b(bonjour|cordialement|merci|veuillez|ci-joint|factures?|comptabilité|madame|monsieur|voici)\b',
    'de': r'\b(hallo|guten tag|sehr geehrte[rn]?|freundlichen|vielen dank|danke|anbei|rechnung(?:en)?|bitte)\b',
    'lb': r'\b(moien|villmools|léif|äddi|merci|rechnung(?:en)?|bis geschwënn|fir)\b',
}


def detect(text):
    text = (text or '').lower()
    scores = {locale: len({match.group(0) for match in re.finditer(pattern, text)})
              for locale, pattern in _MARKERS.items()}
    best = max(scores.values())
    leaders = [locale for locale, score in scores.items() if score == best]
    return leaders[0] if best and len(leaders) == 1 else None


def language(reply=None, text='', default=None):
    """Explicit reply locale, then the tenant's established locale, then markers."""
    reply = reply or {}
    if reply.get('language') in LANGUAGES:
        return reply['language']
    if default in LANGUAGES:
        return default
    return detect(str(reply.get('body', '')) + ' ' + text) or 'en'


def notice(kind, reply=None, text='', default=None):
    return _NOTICES[kind][language(reply, text, default)]
