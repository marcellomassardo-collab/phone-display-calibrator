import locale
import os
import sys

EN = {
    'title': 'Display calibration with your phone', 'builtin': 'Built-in display', 'contrast': 'contrast', 'display': 'Display to calibrate', 'refresh': 'Look again', 'hdr': 'HDR on', 'on': 'corrected now',
    'phone': 'Phone', 'no_adb': 'The connection needs Google\'s "platform-tools" (adb), which are not on this computer.', 'get_adb': 'Download them from Google', 'adb_licence': 'By downloading you accept Google\'s Android SDK licence:\ndeveloper.android.com/studio/terms\n\nDownload about 8 MB?',
    'no_phone': 'No phone on the USB cable.', 'how': 'Android phone, USB data cable. On the phone: Settings > About > tap "Build number" 7 times, then Developer options > USB debugging.',
    'unauthorized': 'Unlock the phone and allow USB debugging.', 'offline': 'The phone is not answering: unplug it and plug it in again.', 'phone_ok': '{name} is connected.',
    'before': 'Before you start:\n•  make the room as dark as you can;\n•  turn off night light / True Tone / f.lux and automatic brightness;\n•  stand the phone still, on its side, so that it sees the whole display;\n•  it takes about 3 minutes. Esc stops everything.',
    'start': 'Start', 'saved': 'Use the last measurement', 'opening': 'Unlock the phone and allow the camera if it asks…',
    'find': 'Point the phone so that it sees the whole display', 'missing': 'I cannot see: {corners}', 'c0': 'top left', 'c1': 'top right', 'c2': 'bottom right', 'c3': 'bottom left',
    'seen': 'I can see everything: leave the phone still', 'hold': 'Perfect. Measuring: do not touch the phone or walk in front', 'done': 'Done. You can take the phone away',
    'result': 'Result', 'level': 'Grey', 'light': 'Light before', 'target': 'Should be', 'after': 'Light after', 'hue0': 'Tint before', 'hue1': 'Tint after',
    'choose': 'Contrast', 'g1.8': 'Soft (1.8): bright room, web', 'g2.0': 'Medium (2.0)', 'g2.2': 'Standard (2.2)', 'g2.4': 'Cinema (2.4): dark room',
    'apply': 'Apply', 'original': 'Back to original', 'applied': 'Applied. It stays after a restart.', 'removed': 'Correction removed.', 'back': 'Back', 'measured_at': '"After" was measured with contrast 2.2.',
    'note': 'Greys are corrected, from black to white. Saturated colours are not: a phone is not precise enough for that. Correct again if you change the picture mode of the display.',
    'cancelled': 'Stopped. Everything is as before.', 'too_small': 'The display looks too small: move the phone closer.', 'not_found': 'The phone never saw the display standing still.', 'moved': 'The phone moved during the measurement: please repeat.',
    'too_bright': 'The display is too bright for this phone, even with the shortest exposure. Lower the brightness or move away.', 'unclear': 'The readings make no sense: is something covering the display, or a light changing?',
    'camera_unsteady': 'The phone gives unsteady readings ({percent:.0f}%): is a light changing in the room?', 'no_answer': 'The app on the phone does not answer. Unlock the phone and try again.', 'camera': 'The camera is not available: allow it on the phone. Some phones do not give RAW pictures to apps.',
    'lost': 'The phone was disconnected.', 'phone_error': 'The phone reports an error: {detail}', 'version': 'The app on the phone is another version: update both.', 'install': 'I could not install the app on the phone: {detail}',
    'driver_refused': 'The graphics driver refused the correction.', 'hdr_needs_windows_11': 'With HDR on, Windows 11 is needed.', 'hdr_not_here': 'With HDR on, this system is not supported yet: turn HDR off.', 'profile_not_active': 'Windows did not activate the colour profile.', 'other': 'Something went wrong: {detail}', 'no_display': 'No display found.',
    'no_net': 'Download failed: {detail}',
}
IT = {
    'title': 'Taratura dello schermo col telefono', 'builtin': 'Schermo integrato', 'contrast': 'contrasto', 'display': 'Schermo da tarare', 'refresh': 'Cerca di nuovo', 'hdr': 'HDR acceso', 'on': 'ora corretto',
    'phone': 'Telefono', 'no_adb': 'Per il collegamento servono i «platform-tools» di Google (adb), che su questo computer non ci sono.', 'get_adb': 'Scaricali da Google', 'adb_licence': 'Scaricandoli accetti la licenza Android SDK di Google:\ndeveloper.android.com/studio/terms\n\nScarico circa 8 MB?',
    'no_phone': 'Nessun telefono sul cavo USB.', 'how': 'Serve un telefono Android con cavo USB per i dati. Sul telefono: Impostazioni > Informazioni > tocca 7 volte «Numero build», poi Opzioni sviluppatore > Debug USB.',
    'unauthorized': 'Sblocca il telefono e consenti il debug USB.', 'offline': 'Il telefono non risponde: stacca e riattacca il cavo.', 'phone_ok': '{name} è collegato.',
    'before': 'Prima di iniziare:\n•  fai più buio che puoi nella stanza;\n•  spegni luce notturna, True Tone, f.lux e luminosità automatica;\n•  metti il telefono fermo, in orizzontale, in modo che veda tutto lo schermo;\n•  servono circa 3 minuti. Esc ferma tutto.',
    'start': 'Inizia', 'saved': 'Usa l\'ultima misura', 'opening': 'Sblocca il telefono e, se lo chiede, consenti la fotocamera…',
    'find': 'Punta il telefono in modo che veda tutto lo schermo', 'missing': 'Non vedo: {corners}', 'c0': 'alto a sinistra', 'c1': 'alto a destra', 'c2': 'basso a destra', 'c3': 'basso a sinistra',
    'seen': 'Vedo tutto: lascia fermo il telefono', 'hold': 'Perfetto. Misuro: non toccare il telefono e non passare davanti', 'done': 'Fatto. Puoi togliere il telefono',
    'result': 'Risultato', 'level': 'Grigio', 'light': 'Luce prima', 'target': 'Luce giusta', 'after': 'Luce dopo', 'hue0': 'Tinta prima', 'hue1': 'Tinta dopo',
    'choose': 'Contrasto', 'g1.8': 'Dolce (1.8): stanza luminosa, web', 'g2.0': 'Medio (2.0)', 'g2.2': 'Normale (2.2)', 'g2.4': 'Cinema (2.4): stanza buia',
    'apply': 'Applica', 'original': 'Torna all\'originale', 'applied': 'Applicato. Resta anche dopo il riavvio.', 'removed': 'Correzione tolta.', 'back': 'Indietro', 'measured_at': 'Il «dopo» è misurato con contrasto 2.2.',
    'note': 'Sono corretti i grigi, dal nero al bianco. I colori accesi no: per quelli un telefono non è abbastanza preciso. Se cambi modalità immagine allo schermo, rifai la taratura.',
    'cancelled': 'Fermato. È tutto come prima.', 'too_small': 'Lo schermo si vede troppo piccolo: avvicina il telefono.', 'not_found': 'Il telefono non ha mai visto lo schermo da fermo.', 'moved': 'Il telefono si è mosso durante la misura: va rifatta.',
    'too_bright': 'Lo schermo è troppo luminoso per questo telefono, anche con lo scatto più corto. Abbassa la luminosità o allontanati.', 'unclear': 'Le letture non hanno senso: c\'è qualcosa davanti allo schermo, o una luce che cambia?',
    'camera_unsteady': 'Il telefono dà letture instabili ({percent:.0f}%): c\'è una luce che cambia nella stanza?', 'no_answer': 'L\'app sul telefono non risponde. Sblocca il telefono e riprova.', 'camera': 'La fotocamera non è disponibile: consentila sul telefono. Alcuni telefoni non concedono le foto RAW alle app.',
    'lost': 'Il telefono si è scollegato.', 'phone_error': 'Il telefono segnala un errore: {detail}', 'version': 'L\'app sul telefono è di un\'altra versione: aggiorna entrambi.', 'install': 'Non riesco a installare l\'app sul telefono: {detail}',
    'driver_refused': 'La scheda video ha rifiutato la correzione.', 'hdr_needs_windows_11': 'Con l\'HDR acceso serve Windows 11.', 'hdr_not_here': 'Con l\'HDR acceso questo sistema non è ancora supportato: spegni l\'HDR.', 'profile_not_active': 'Windows non ha attivato il profilo colore.', 'other': 'Qualcosa non ha funzionato: {detail}', 'no_display': 'Nessuno schermo trovato.',
    'no_net': 'Scaricamento fallito: {detail}',
}


def language():
    if os.environ.get('PDC_LANG'):
        return os.environ['PDC_LANG'][:2]
    if sys.platform == 'win32':
        import ctypes
        return 'it' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 0x10 else 'en'
    if sys.platform == 'darwin':
        from .displays import run
        t = run('defaults', 'read', '-g', 'AppleLanguages') or ''
        return 'it' if t.strip(' (\n"').startswith('it') else 'en'
    return 'it' if (os.environ.get('LC_ALL') or os.environ.get('LANG') or (locale.getlocale()[0] or '')).startswith('it') else 'en'


TABLE = IT if language() == 'it' else EN


def t(key, **kw):
    s = TABLE.get(key) or EN[key]
    return s.format(**kw) if kw else s
