"""Factual post-session notices, with no extra model invocation."""
import re

_NOTICES = {
 'report_delivery': {
  'en': 'Some draft reports could not be generated or delivered. Available drafts remain accessible; the missing reports are recorded for follow-up.',
  'fr': 'Certains projets de rapports n’ont pas pu être générés ou livrés. Les projets disponibles restent accessibles ; les rapports manquants sont consignés pour suivi.',
  'de': 'Einige Berichtsentwürfe konnten nicht erstellt oder bereitgestellt werden. Verfügbare Entwürfe bleiben zugänglich; fehlende Berichte sind zur Nachverfolgung vermerkt.',
  'lb': 'E puer Rapportentwërf konnten net erstallt oder geliwwert ginn. Verfügbar Entwërf bleiwen zougänglech; feelend Rapporte si fir de Suivi festgehalen.',
 },
 'processing_failed': {
  'en': 'I could not finish processing your request. Your documents and any recorded ledger operations are preserved. Unconfirmed operations require recovery checks before any retry; this message does not confirm completion. You do not need to resend your documents.',
  'fr': 'Le traitement n’a pas pu être terminé. Vos documents et les opérations déjà enregistrées sont conservés. Les opérations non confirmées doivent être vérifiées avant toute nouvelle tentative ; ce message ne confirme pas l’achèvement du travail. Il n’est pas nécessaire de renvoyer vos documents.',
  'de': 'Die Bearbeitung konnte nicht abgeschlossen werden. Ihre Unterlagen und bereits erfasste Buchungen bleiben erhalten. Unbestätigte Vorgänge müssen vor einem erneuten Versuch geprüft werden; diese Nachricht bestätigt keinen Abschluss. Sie müssen Ihre Unterlagen nicht erneut senden.',
  'lb': 'D’Veraarbechtung konnt net ofgeschloss ginn. Är Dokumenter an déi enregistréiert Buchunge bleiwen erhalen. Onbestätegt Operatioune musse virun engem neie Versuch iwwerpréift ginn; dës Noriicht bestätegt keen Ofschloss. Dir musst Är Dokumenter net nach eng Kéier schécken.',
 }}


def language(reply=None, text=''):
    reply = reply or {}
    if reply.get('language') in {'en', 'fr', 'de', 'lb'}:
        return reply['language']
    # Legacy jobs have no explicit locale. Only recognizable correspondence
    # markers are used; amounts, identifiers and accounting treatment are untouched.
    text = (reply.get('body', '') + ' ' + text).lower()
    for locale, pattern in [('fr', r'\b(bonjour|cordialement|merci|factures|comptabilité)\b'),
                            ('de', r'\b(guten tag|freundlichen|vielen dank|rechnungen)\b'),
                            ('lb', r'\b(moien|merci villmools|léif)\b')]:
        if re.search(pattern, text): return locale
    return 'en'


def notice(kind, reply=None, text=''):
    return _NOTICES[kind][language(reply, text)]
