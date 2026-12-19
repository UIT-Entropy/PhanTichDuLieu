"""Research scope review using cached Store genres and explicit product descriptions."""

GAMEPLAY_GENRES = {
    "Action",
    "Adventure",
    "Casual",
    "Indie",
    "Massively Multiplayer",
    "Racing",
    "RPG",
    "Simulation",
    "Sports",
    "Strategy",
}
SOFTWARE_GENRES = {
    "Utilities",
    "Design & Illustration",
    "Animation & Modeling",
    "Game Development",
    "Audio Production",
    "Software Training",
    "Web Publishing",
    "Photo Editing",
    "Video Production",
    "Accounting",
    "Movie",
}

# Their cached descriptions explicitly identify playable programming games.
REVIEWED_EDUCATIONAL_GAMES = {1260310, 1876660}

# These mixed-label products explicitly describe software/tool purposes in the
# cached short_description. Genuine games with mixed labels remain eligible.
REVIEWED_UTILITIES = {
    798810: "VR locomotion utility",
    1006710: "desktop dock utility",
    1096550: "desktop wallpaper software",
    1121930: "beatmap editor",
    1153860: "meditation training application",
    1222360: "hardware driver",
    1325860: "VTuber software",
    1343730: "screensaver customization",
    1358800: "music visualizer",
    1463740: "HTML to APK compiler",
    1473030: "writing application",
    1487080: "avatar clothing creation tool",
    1500130: "computer monitoring software",
    1527140: "map rendering program",
    1570130: "game development tool",
    1593790: "visual novel authoring tool",
    1606490: "cursor customization utility",
    1632890: "floor-plan software",
    1632910: "image editor",
    1716070: "floor-plan software",
    1727320: "media player",
    1757900: "image viewing software",
    1833100: "video frame interpolation",
    1836380: "audio programming environment",
    1870810: "physics teaching software",
    1895630: "3D posing tool",
    1897570: "physics teaching software",
    1903810: "stream chat bot",
    1949650: "music composition tool",
    2314730: "stream scheduling utility",
    2370570: "VR tracking utility",
    2378840: "anatomy posing reference tool",
    2386980: "3D sculpting software",
    2407480: "music creation software",
    2522350: "game development software",
    2588630: "gesture-control utility",
    2603950: "save management utility",
    2616260: "audio sample player",
    2622140: "VR input/overlay utility",
    2659520: "image creation tool",
    2673460: "pilot test preparation application",
    2698620: "audio analyzer/player",
    2752040: "controller/media overlay",
    2793470: "desktop display software",
    3047330: "professional radar training simulator",
    3279360: "programming practice tool",
    3302860: "visibility overlay utility",
    3309720: "GPU benchmark",
    3317190: "music-video authoring tool",
    3367970: "chess database software",
    1118310: "emulator frontend",
    826480: "VR hardware benchmark",
    1422050: "user-interface prototype",
    954280: "NES emulator and VR visualization frontend",
    377030: "language learning system",
    400650: "guitar lesson software",
    1035340: "medical teaching application",
    1074870: "typing tutorial program",
    1136210: "surgical training simulator",
    1170750: "Morse code training application",
}


def exclusion_reason(appid, genres):
    if int(appid) in REVIEWED_EDUCATIONAL_GAMES:
        return None
    if int(appid) in REVIEWED_UTILITIES:
        return "cached_description_review: " + REVIEWED_UTILITIES[int(appid)]
    labels = set(genres)
    if labels & SOFTWARE_GENRES and not labels & GAMEPLAY_GENRES:
        return "software_or_media_genres_without_gameplay_genre"
    return None


def filter_game_scope(frame):
    reasons = [exclusion_reason(appid, genres) for appid, genres in zip(frame.appid, frame.genres)]
    mask = [reason is None for reason in reasons]
    kept = frame.loc[mask].copy()
    removed = frame.loc[[not value for value in mask]].copy()
    removed["scope_exclusion_reason"] = [reason for reason in reasons if reason is not None]
    return kept, removed
