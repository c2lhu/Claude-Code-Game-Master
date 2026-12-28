#!/usr/bin/env bash
# gm-statusline.sh - Always-on game HUD for the AI Game Master.
#
# Auto-derives a heads-up display from the active campaign's state files
# (character.json, npcs.json, combat_state.json, campaign-overview.json). A line
# appears only when there is something to put on it. The agent does NOTHING
# extra: these files are already persisted every turn per the golden rule,
# and Claude Code re-runs this script after every assistant message.
#
# Wired via the project's .claude/settings.json `statusLine` setting, so it
# only overrides the global status line inside this repo.

input=$(cat)  # Claude Code JSON payload on stdin (unused; we read state files)

# Anchor to repo root via this script's location, not cwd.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 256-color palette (kept light: docs warn multi-line + heavy ANSI can glitch)
GREEN=$'\033[38;5;42m'
AMBER=$'\033[38;5;214m'
RED=$'\033[38;5;203m'
TEAL=$'\033[38;5;51m'
GOLD=$'\033[38;5;220m'
DIM=$'\033[38;5;244m'
FAINT=$'\033[38;5;238m'
BOLD=$'\033[1m'
RESET=$'\033[0m'
SEP="${DIM}·${RESET}"
SEPV="${FAINT}│${RESET}"   # vertical segment separator for the vitals line

# Horizontal rule that frames the HUD (drawn both above and below it) to set it
# apart from the conversation above and the input/permissions area below. Width
# auto-detects the terminal; falls back to 80 when stdout is not a tty (the usual
# case for a status-line subprocess). Args let the rule react to danger state:
#   divider [rule_color] [ornament_color]
# Defaults are a calm faint rule with a teal ornament.
COLS=$(tput cols 2>/dev/null)
case "$COLS" in ''|*[!0-9]*) COLS=80 ;; esac
[ "$COLS" -gt 120 ] && COLS=120
[ "$COLS" -lt 24  ] && COLS=24

divider() {
    local rule="${1:-$FAINT}" orn="${2:-$TEAL}"
    local cols="$COLS" mid half left right
    mid="◆"                                  # single-width ornament (no wrap)
    half=$(( (cols - 1) / 2 ))
    printf -v left  '%*s' "$half" '';            left="${left// /─}"
    printf -v right '%*s' "$(( cols - 1 - half ))" ''; right="${right// /─}"
    printf '%s%s%s%s%s%s%s\n' "$rule" "$left" "$orn" "$mid" "$rule" "$right" "$RESET"
}

ACTIVE_FILE="$ROOT/world-state/active-campaign.txt"
if [ ! -f "$ACTIVE_FILE" ] || [ ! -s "$ACTIVE_FILE" ]; then
    divider
    printf '%s⚔ %sGM%s  %sno campaign yet%s  %s  %s%s/gm%s %sto begin — import a book, build a world, or jump into a one-shot%s\n' \
        "$TEAL" "$BOLD" "$RESET" "$DIM" "$RESET" "$SEP" "$BOLD" "$TEAL" "$RESET" "$DIM" "$RESET"
    divider
    exit 0
fi
ACTIVE=$(tr -d '[:space:]' < "$ACTIVE_FILE")

CAMP="$ROOT/world-state/campaigns/$ACTIVE"
CHAR="$CAMP/character.json"
OVER="$CAMP/campaign-overview.json"

if [ ! -f "$CHAR" ]; then
    divider
    printf '%s⚔ %sGM%s  %s%s%s  %sno character yet%s  %s  %s%s/gm%s %sto begin — "who are you in this world?"%s\n' \
        "$TEAL" "$BOLD" "$RESET" "$BOLD" "$ACTIVE" "$RESET" "$DIM" "$RESET" "$SEP" "$BOLD" "$TEAL" "$RESET" "$DIM" "$RESET"
    divider
    exit 0
fi

# --- Character fields -------------------------------------------------------
# Sheets differ: xp and hp may be a plain number or an object, and fields may be
# missing. `at` never fails, so one odd field cannot blank the whole bar. Fields are
# joined on the unit separator because `read` would swallow empty ones between tabs.
# A platinum piece is 5 gold in AD&D 2e, 10 later.
PPGP=$(jq -r 'if .kit == "adnd2e" then 5 else 10 end' "$CAMP/ruleset.json" 2>/dev/null) ; [ -n "$PPGP" ] || PPGP=10
IFS=$'\x1f' read -r NAME RACE CLASS LEVEL AC TOUCH FLAT THAC0 GP HP_CUR HP_MAX XP_CUR XP_NEXT LIFE LOC < <(
    jq -r --argjson pp "$PPGP" '
      def at(k): if type == "object" then .[k] else null end;
      def num: if type == "number" then . else null end;
      (.hp // (at("vitals") | at("hp"))) as $hp
      | (.xp // (at("progression") | at("xp"))) as $xp
      | [ (.name // (at("identity") | at("name")) // "?"),
          (.race // (at("identity") | at("race")) // ""),
          (.class // (at("identity") | at("class")) // ""),
          (.level // (at("progression") | at("level")) // 1),
          (.ac // (at("vitals") | at("ac")) // "?"),
          (.ac_touch // ""), (.ac_flat_footed // ""), (.thac0 // ""),
          (. as $s | ((.valuables | if type == "array" then map(select(type == "object" and .name)) else [] end)) as $v
           | (((.gold // (at("inventory") | at("gold")) // 0) | tostring) + "gp"
            + ((.coins | if type == "object" then . else {} end) as $c
               | [ ("pp", "ep", "sp", "cp") | select(($c[.] // 0) != 0) | " \($c[.])\(.)" ] | join(""))) as $purse
           | if ($v | length) == 0 then $purse else
               (($s.coins | if type == "object" then . else {} end) as $c
                | (($s.gold | num) // 0) + (($c.pp // 0) * $pp) + (($c.ep // 0) / 2) + (($c.sp // 0) / 10) + (($c.cp // 0) / 100)
                  + ($v | map(((.count // 1) * (.each // 0))) | add) | floor | tostring) + "gp"
               + " (" + $purse + " + " + ($v | map((if (.count // 1) > 1 then "\(.count) " else "" end) + .name) | join(", ")) + ")"
             end),
          (($hp | at("current")) // ($hp | num) // 0),
          (($hp | at("max")) // ($hp | num) // 0),
          (($xp | at("current")) // ($xp | num) // 0),
          (($xp | at("next_level")) // 0),
          (.status // ""),
          (.current_location // (at("details") | at("current_location")) // "?")
        ] | map(tostring) | join("\u001f")' "$CHAR" 2>/dev/null
)

# Conditions array -> status label; fall back to HP-derived state.
CONDS=$(jq -r '(.conditions // []) | map(tostring | select(test("^expended:"; "i") | not) | sub("\\s*\\(.*$"; "")) | join(", ")' "$CHAR" 2>/dev/null)

# --- Overview fields (location/time/date) -----------------------------------
DATE="" ; TOD="" ; OLOC=""
if [ -f "$OVER" ]; then
    IFS=$'\x1f' read -r DATE TOD OLOC < <(
        jq -r '[ (.current_date // ""), (.time_of_day // ""), (.player_position.current_location // "") ] | join("\u001f")' "$OVER"
    )
fi
# Prefer overview's live location if present.
[ -n "$OLOC" ] && LOC="$OLOC"

# --- HP bar -----------------------------------------------------------------
BAR_W=10
if [ "$HP_MAX" -gt 0 ] 2>/dev/null; then
    PCT=$(( HP_CUR * 100 / HP_MAX ))
    FILLED=$(( HP_CUR * BAR_W / HP_MAX ))
else
    PCT=0 ; FILLED=0
fi
[ "$FILLED" -gt "$BAR_W" ] && FILLED=$BAR_W
[ "$FILLED" -lt 0 ] && FILLED=0
EMPTY=$(( BAR_W - FILLED ))

# HP state drives the bar color AND the frame: calm when healthy, amber when
# wounded, a bold red glow when critical.
if   [ "$PCT" -ge 50 ]; then HPC="$GREEN"; STATE="Normal";   RULEC="$FAINT";        ORNC="$TEAL";          STATEC="$DIM"
elif [ "$PCT" -ge 25 ]; then HPC="$AMBER"; STATE="Wounded";  RULEC="$AMBER";        ORNC="$AMBER";         STATEC="$AMBER"
else                         HPC="$RED";   STATE="Critical"; RULEC="${BOLD}${RED}"; ORNC="${BOLD}${RED}";  STATEC="${BOLD}${RED}"
fi

# At or below 0 HP the sheet's own word (disabled, dying, dead) says the most.
case "$LIFE" in disabled|dying|dead) STATE="$(printf '%s' "$LIFE" | tr '[:lower:]' '[:upper:]')"; STATEC="${BOLD}${RED}" ;; esac

# Edition extras, only when the sheet has them.
# Effects carry their numbers in their text: "Magic Circle vs Evil (+2 AC, +2 saves)".
# Lines "ac<US>..." and "saves<US>..." say what they come to (same rules as
# game_core.effect_bonus; a plus is better protection, also for AD&D's low AC).
AC_NOW="" ; SAVES_NOW=""
while IFS=$'\x1f' read -r TAG TEXT; do
    case "$TAG" in ac) AC_NOW="$TEXT" ;; saves) SAVES_NOW="$TEXT" ;; esac
done < <(
    jq -r '
      def bonus(what): [ (.conditions // [])[] | tostring
          # the same reading as game_core.effect_bonus
          | . as $text
          | (capture("(?<n>[+-]\\d+)\\s+(?<gap>([a-z]+\\s+){0,3}?)" + what + "\\b(\\s+(vs\\.?|against)\\s+(?<v>[^,;)]+))?"; "i")
             // empty | select(.gap | test("\\b(fort|ref|will)"; "i") | not))
          | {n: (.n | ltrimstr("+") | tonumber),
             # named kinds do not add up with their own kind (game_core._stacked)
             t: ((.gap | capture("\\b(?<t>deflection|natural|armou?r|shield|morale|luck|sacred|profane|insight|resistance|competence|enhancement)\\b"; "i") | .t | ascii_downcase | sub("armour"; "armor")) // ""),
             v: (($text | split("(")[0] | capture("\\b(vs\\.?|against)\\s+(?<v>.+)"; "i") | .v | sub("\\s+$"; "")) // .v // "")} ]
        | def total: (map(select(.t == "" or .n < 0) | .n) | add // 0)
            + (map(select(.t != "" and .n > 0)) | group_by(.t) | map(map(.n) | max) | add // 0);
          map(select(.v == "")) as $always
        | group_by(.v) | map({v: .[0].v, n: (if .[0].v == "" then total else (($always + .) | total) - ($always | total) end)})
        | map(select(.n != 0));
      def signed: if . > 0 then "+\(.)" else "\(.)" end;
      (if .thac0 != null then -1 else 1 end) as $dir
      | (bonus("AC")) as $ac | (($ac | map(select(.v == "") | .n))[0] // 0) as $all
      | (if (.ac | type) == "number" and ($ac | length) > 0 then
           "ac\u001f" + ([ (if $all != 0 then "\(.ac + $dir * $all)" else empty end),
                          (.ac as $b | $ac[] | select(.v != "") | "\($b + $dir * ($all + .n)) vs \(.v)") ] | join(", "))
         else empty end),
        (bonus("saves") | select(length > 0)
         | "saves\u001f" + (map((.n | signed) + (if .v != "" then " vs \(.v)" else "" end)) | join(", ")))
    ' "$CHAR" 2>/dev/null
)

ACX="$AC"
[ -n "$AC_NOW" ] && ACX="$AC → ${BOLD}${AC_NOW}${RESET}"
[ -n "$TOUCH$FLAT" ] && ACX="$ACX ${DIM}(touch ${TOUCH:-?}, flat ${FLAT:-?})${RESET}"
[ -n "$THAC0" ] && ACX="$ACX ${SEPV} ${DIM}THAC0${RESET} $THAC0"
XPX="$XP_CUR"
[ "$XP_NEXT" != 0 ] && XPX="$XP_CUR/$XP_NEXT"

BAR=""
[ "$FILLED" -gt 0 ] && printf -v F "%${FILLED}s" && BAR="${F// /█}"
[ "$EMPTY"  -gt 0 ] && printf -v E "%${EMPTY}s"  && BAR="${BAR}${E// /░}"

# --- The hero's working numbers ---------------------------------------------
# One tagged line per fact: "saves<US>Fort +6  Ref +11", "weapon<US>...". AD&D saves
# are target numbers, so they carry no sign (those sheets have a thac0).
US=$'\x1f'
SAVES="" ; INIT="" ; MOVE="" ; SKILLS="" ; WEAPON="" ; READY="" ; SLOTS="" ; USES="" ; STANCE="" ; FEATS=""
while IFS="$US" read -r TAG TEXT; do
    case "$TAG" in
        saves) SAVES="$TEXT" ;; init) INIT="$TEXT" ;; move) MOVE="$TEXT" ;; skills) SKILLS="$TEXT" ;;
        weapon) WEAPON="$TEXT" ;; ready) READY="${READY:+$READY; }$TEXT" ;; slots) SLOTS="$TEXT" ;; stance) STANCE="$TEXT" ;; uses) USES="$TEXT" ;; feats) FEATS="$TEXT" ;;
    esac
done < <(
    jq -r '
      def signed: if type == "number" then (if . >= 0 then "+\(.)" else "\(.)" end) else tostring end;
      def cap: (.[0:1] | ascii_upcase) + .[1:];
      def ordinal: (.[:-1]) as $class | .[-1:] | $class + ({"0": "0", "1": "1st", "2": "2nd", "3": "3rd"}[.] // . + "th");
      def list(k): (.[k] // []) | if type == "array" then map(select(type == "string")) else [] end;
      # "Readied (5): A, B" -> "A, B" for the first feature with that opening
      def feature(re): [list("features")[] | select(test("^(" + re + ")[^:]*:"; "i")) | sub("^[^:]*:\\s*"; "")][0] // empty;
      (.thac0 != null) as $adnd
      | (if (.saves | type) == "object" then
           "saves\u001f" + (.saves | to_entries | map("\(.key | cap) \(if $adnd then .value else (.value | signed) end)") | join("  "))
         else empty end),
        (if .initiative != null then "init\u001f\(.initiative | signed)" else empty end),
        # feet, or the bare AD&D movement rate
        (if (.speed | type) == "number" then "move\u001f\(.speed) ft"
         elif (.speed // .movement) != null then "move\u001f\(.speed // .movement)" else empty end),
        (if (.skills | type) == "object" then
           (.skills | to_entries | map(select(.value | type == "number")) | sort_by(-.value) | .[0:5]
            | map("\(.key | cap) \(.value | signed)") | join(", ") | select(. != "") | "skills\u001f" + .)
         else empty end),
        ([list("equipment")[] | select(test("\\d*d\\d"))][0] // empty | "weapon\u001f" + .),
        # "Expended: Sudden Leap" among the conditions takes it off the ready list
        ([(.conditions // [])[] | tostring | select(test("^expended:"; "i")) | sub("^[^:]*:\\s*"; "") | ascii_downcase] as $spent
         | feature("readied|prepared|memorized") | split(", ")
         # "Fireball x2" is two of them: spending one leaves one
         | [.[] | (capture("^(?<n>.*?) x(?<c>[0-9]+)$") // {n: ., c: "1"}) | .n as $n | range(.c | tonumber) | $n]
         | reduce $spent[] as $s (.; (map(ascii_downcase) | index($s)) as $i | if $i == null then . else del(.[$i]) end)
         | reduce .[] as $n ([]; (map(.[0]) | index($n)) as $i | if $i == null then . + [[$n, 1]] else .[$i][1] += 1 end)
         | map(if .[1] > 1 then "\(.[0]) x\(.[1])" else .[0] end) as $left
         | "ready\u001f" + (if ($left | length) > 0 then ($left | join(", ")) else "none" end)
           + (if ($spent | length) > 0 then "  (\($spent | length) spent)" else "" end)),
        (feature("spell slots|slots") | "slots\u001f" + .),
        # Kept by gm-spells.sh; these win over a hand-written "Spell slots:" line
        ((.spells?.slots? // {}) | to_entries | sort_by(.key) | select(length > 0)
         | "slots\u001f" + (map("\(.key | ordinal) \(.value.left)/\(.value.max)") | join(", "))),
        ([(.spells?.uses? // {}), (.spells?.charges? // {}) | to_entries[] | "\(.key) \(.value.left)/\(.value.max)"]
         | select(length > 0) | "uses\u001f" + join(", ")),
        ((.spells?.prepared? // {}) | to_entries | sort_by(.key) | select(length > 0)
         | "ready\u001f" + (map("\(.key | ordinal): " + ([.value[] | select(.left > 0)
             | .name + (if .left > 1 then " x\(.left)" else "" end)] | join(", ") | if . == "" then "none" else . end)) | join("; "))),
        (feature("stances?") | "stance\u001f" + .),
        # "Feats: A, B" or one "Feat: A" per line; long asides and rules text are dropped
        ([list("features")[] | select(test("^feats?[^:]*:"; "i")) | sub("^[^:]*:\\s*"; "")
          | gsub("\\s*\\([^)]{25,}\\)"; "") | sub(":.*$"; "")] | join(", ") | select(. != "") | "feats\u001f" + .)
    ' "$CHAR" 2>/dev/null
)

# --- Party and fight --------------------------------------------------------
hp_color() {  # current max
    case "$1$2" in *[!0-9-]*) printf '%s' "$DIM"; return ;; esac
    if   [ "$1" -le 0 ] 2>/dev/null || [ "$(( $1 * 4 ))" -lt "$2" ] 2>/dev/null; then printf '%s' "${BOLD}${RED}"
    elif [ "$(( $1 * 2 ))" -lt "$2" ] 2>/dev/null; then printf '%s' "$AMBER"
    else printf '%s' "$GREEN"; fi
}

PARTY="" PARTY_LEN=0
if [ -f "$CAMP/npcs.json" ]; then
    while IFS="$US" read -r WHO CUR MAX WITH; do
        [ -z "$WHO" ] && continue
        # Break between people, never inside one: an overlong line is cut off on screen.
        PLAIN="$WHO $CUR/$MAX${WITH:+ ($WITH)}"
        if [ -n "$PARTY" ] && [ $(( PARTY_LEN + 2 + ${#PLAIN} )) -gt $(( COLS - 8 )) ]; then
            PARTY="$PARTY"$'\n        ' ; PARTY_LEN=0
        elif [ -n "$PARTY" ]; then
            PARTY="$PARTY  " ; PARTY_LEN=$(( PARTY_LEN + 2 ))
        fi
        PARTY_LEN=$(( PARTY_LEN + ${#PLAIN} ))
        PARTY="${PARTY}${WHO} $(hp_color "$CUR" "$MAX")${CUR}/${MAX}${RESET}${WITH:+ ${DIM}(${WITH})${RESET}}"
    done < <(jq -r '
        to_entries[] | select((.value | type) == "object" and .value.is_party_member == true)
        | (.value.character_sheet // {}) as $s
        | [ (.key | sub("^(sir|dame|lord|lady|brother|sister|father|mother|captain|master|the) +(?=.)"; ""; "i") | split(" ")[0]), ($s.hp.current? // "?"), ($s.hp.max? // "?"),
            # "Aid (+5 max HP, 8 hours)" -> "Aid"
            ((if $s.level_up_pending then ["level up!"] else [] end)
             + (($s.conditions // []) | map(tostring | sub("\\s*\\(.*$"; "")
                 | if test("^unconscious"; "i") then "down" elif test("^dying"; "i") then "dying"
                   elif test("^helpless"; "i") then "helpless" elif length > 24 then .[0:23] + "…" else . end)) | join(", ")) ]
        | map(tostring) | join("\u001f")' "$CAMP/npcs.json" 2>/dev/null)
fi

# Enemies show how hurt they look, never their hit points: this is the player's screen.
FIGHT=""
if [ -s "$CAMP/combat_state.json" ]; then
    FIGHT=$(jq -r '
        select(((.combatants // []) | length) > 0)
        | (.turn_index // 0) as $t
        | def away: .left == true or ((.conditions // []) | any(tostring | ascii_downcase
              | test("^\\s*(escaped|fled|gone|left|captured|surrendered)\\s*$")));
          def down: .side != "party" and .hp_current <= 0;
        "Round \(.round // 1): " + ([.combatants | to_entries[] | select(.value | (away or down) | not)
            | .value as $c | ($c.hp_current / ([$c.hp_max, 1] | max)) as $r
            | (if .key == $t then "▶ " else "" end) + $c.name
              # hit points of heroes are on the lines above, from their own sheets
              + (if $c.side == "party" then "" else " [" + (if $r <= 0 then "Down" elif $r < 0.25 then "Critical" elif $r < 0.5 then "Bloodied"
                 elif $r <= 0.75 then "Wounded" else "Healthy" end)
              + (if (($c.conditions // []) | length) > 0 then ", " + ($c.conditions | join(", ")) else "" end) + "]" end)]
            | join("  "))
          + ([.combatants[] | select((away | not) and down)] | length | if . > 0 then "  💀 \(.)" else "" end)
        ' "$CAMP/combat_state.json" 2>/dev/null)
fi

# fact <label> <text>: a dim label and its text, on at most two lines of the
# terminal's width, broken after a comma or a space.
fact() {
    [ -z "$2" ] && return
    local room=$(( COLS - ${#1} - 3 )) text="$2" first
    if [ "${#text}" -gt "$room" ]; then
        first="${text:0:$room}"
        case "$first" in *", "*) first="${first%, *}," ;; *" "*) first="${first% *}" ;; esac
        text="${text:${#first}}" ; text="${text# }"
        printf '  %s%s%s %s\n' "$DIM" "$1" "$RESET" "$first"
        [ "${#text}" -gt "$room" ] && text="${text:0:$(( room - 1 ))}…"
        printf '  %*s %s\n' "${#1}" '' "$text"
    else
        printf '  %s%s%s %s\n' "$DIM" "$1" "$RESET" "$text"
    fi
}

# --- Render -------------------------------------------------------
# Build each line as a string, then emit. Clearer than one packed printf.

L1="${TEAL}⚔ ${BOLD}${NAME}${RESET}  ${DIM}Lv${LEVEL} ${RACE} ${CLASS}${RESET}  ${SEP}  ${AMBER}${LOC}${RESET}"
L2="  HP ${HPC}${BAR}${RESET} ${HP_CUR}/${HP_MAX} ${SEPV} ${DIM}AC${RESET} ${ACX} ${SEPV} ${GOLD}${GP}${RESET} ${SEPV} ${DIM}XP${RESET} ${XPX} ${SEPV} ${STATEC}${STATE}${RESET}"

# Top rule — frames the HUD off from the conversation above.
divider "$RULEC" "$ORNC"

printf '%s\n' "$L1"
printf '%s\n' "$L2"

[ "$(jq -r '.level_up_pending // false' "$CHAR" 2>/dev/null)" = true ] && CONDS="level up!${CONDS:+, $CONDS}"
fact "Effects" "$CONDS"
LINE="$SAVES${SAVES_NOW:+  ($SAVES_NOW)}"
[ -n "$INIT" ] && LINE="${LINE:+$LINE  │  }Initiative $INIT"
[ -n "$MOVE" ] && LINE="${LINE:+$LINE  │  }Move $MOVE"
fact "Saves" "$LINE"
fact "Skills" "$SKILLS"
fact "Weapon" "$WEAPON"
fact "Ready" "$READY"
fact "Slots" "$SLOTS"
fact "Uses" "$USES"
fact "Stances" "$STANCE"
fact "Feats" "$FEATS"
[ -n "$PARTY" ] && printf '  %sParty%s %s\n' "$DIM" "$RESET" "$PARTY"
[ -n "$FIGHT" ] && fact "⚔ Fight" "$FIGHT"

# World clock (only if we have it)
if [ -n "$DATE" ] || [ -n "$TOD" ]; then
    printf '  %s%s %s %s%s\n' "$DIM" "$DATE" "$SEP" "$TOD" "$RESET"
fi

# Closing rule — separates the HUD from the input / permissions area below.
divider "$RULEC" "$ORNC"
