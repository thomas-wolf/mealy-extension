from app.waiting import best_wait, find_waits, steps_of


def one(text):
    w = find_waits([text])
    return w[0] if w else None


def test_teig_gehen_lassen():
    w = one("Den Teig abdecken und 1 Stunde gehen lassen. Danach ausrollen.")
    assert (w.what, w.label, w.minutes, w.overnight) == ("Teig gehen lassen", "1 Std.", 60, False)
    assert w.text.startswith("Den Teig abdecken")


def test_marinade_mit_spanne():
    w = one("Das Fleisch in die Marinade legen und 2-3 Stunden marinieren.")
    assert (w.what, w.label, w.minutes) == ("Marinieren", "2–3 Std.", 180)


def test_ueber_nacht_ist_vorbereitung_am_vortag():
    w = one("Die Bohnen über Nacht in Wasser einweichen.")
    assert (w.what, w.label, w.overnight) == ("Einweichen", "über Nacht", True)
    assert one("Am Vortag die Brühe kochen.").what == "Vorbereiten"


def test_zahlwoerter_und_halbe_stunde():
    assert one("Mindestens eine Stunde im Kühlschrank ziehen lassen.").minutes == 60
    assert one("Ein bis zwei Stunden durchziehen lassen.").label == "1–2 Std."
    assert one("Eine halbe Stunde ruhen lassen.").minutes == 30


def test_lange_dauer_gilt_wie_ueber_nacht():
    w = one("Den Teig 12 Stunden im Kühlschrank gehen lassen.")
    assert w.overnight and w.minutes == 720


def test_kurze_ruhezeiten_und_normale_schritte_zaehlen_nicht():
    for t in ["Das Steak 5 Minuten ruhen lassen.", "Den Tee 10 Minuten ziehen lassen.", "Den Reis 20 Minuten quellen lassen.",
              "Bei 180 Grad 40 Minuten backen.", "Den Ofen vorheizen und die Zwiebeln hacken.", "Reste vom Vortag verwenden."]:
        assert one(t) is None, t


def test_laengste_zuerst_und_best_wait_aus_rezept():
    detail = {"recipeInstructions": [
        {"title": "Teig", "summary": "", "text": "Alles verkneten. 1 Stunde gehen lassen."},
        {"title": "", "summary": "", "text": "Zusätzlich das Gemüse 2 Stunden marinieren. Danach braten."},
    ]}
    assert steps_of(detail)[0].startswith("Teig")
    assert best_wait(detail)["what"] == "Marinieren"
    assert [w.minutes for w in find_waits(steps_of(detail))] == [120, 60]
    assert best_wait({}) is None and best_wait({"recipeInstructions": None}) is None


def test_ca_und_dezimalzahlen_trennen_keine_saetze():
    w = one("Den Teig ca. 1,5 Stunden gehen lassen.")
    assert w.minutes == 90 and w.label == "1,5 Std."
