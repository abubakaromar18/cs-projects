// Word lists.
//
// ANSWERS is the curated pool the daily puzzle draws from: common,
// unambiguous five-letter words. EXTRA_GUESSES are additional words a player
// may type as a guess but that will never be the answer. Together they form
// the dictionary used to reject gibberish guesses.
//
// The lists are deliberately small enough to ship in the bundle; see the
// README for how to swap in a larger dictionary.

const ANSWERS_RAW = `
about above abuse actor acute admit adopt adult after again agent agree ahead
alarm album alert alike alive allow alone along alter among anger angle angry
apart apple apply arena argue arise array aside asset audio audit avoid award
aware badly baker basic basis beach begin being below bench birth black blade
blame blank blast blend blind block blood board boost booth brain brand brave
bread break breed brief bring broad brown brush build built buyer cabin cable
candy carry catch cause chain chair chalk charm chart chase cheap check chess
chest chief child china chose civil claim class clean clear clerk click climb
clock close cloud coach coast could count court cover crack craft crane crash
cream crime cross crowd crown curve cycle daily dance dated dealt death debut
delay depth doing doubt dozen draft drama drawn dream dress drink drive drove
dying eager early earth eight elite empty enemy enjoy enter entry equal error
event every exact exist extra faith false fault fiber field fifth fifty fight
final first flame flash fleet flesh float floor flour fluid focus force forth
forty forum found frame fresh front frost fruit fully funny giant given glass
globe glory grace grade grain grand grant grape grass grave great green gross
group grown guard guess guest guide happy harsh heart heavy hello hence honey
horse hotel house human humor ideal image imply index inner input issue joint
judge juice knife known label large laser later laugh layer learn lease least
leave legal lemon level light limit local logic loose lower lucky lunch magic
major maker march match maybe mayor meant medal media metal might minor minus
mixed model money month moral motor mount mouse mouth movie music naked nerve
never newly night noise north noted novel nurse ocean offer often olive onion
order other ought outer owner paint panel paper party peace pearl phase phone
photo piano piece pilot pitch place plain plane plant plate point pound power
press price pride prime print prior prize proof proud prove queen quick quiet
quite radio raise range rapid ratio reach ready refer relax reply right river
robot rough round route royal rural salad scale scene scope score sense serve
seven shade shake shall shape share sharp sheep sheet shelf shell shift shine
shirt shock shoot short shown sight since sixty skill sleep slice slide small
smart smile smoke solid solve sorry sound south space spare speak speed spend
spent spice split spoke sport staff stage stair stake stand start state steam
steel stick still stock stone stood store storm story strip stuck study stuff
style sugar suite sunny super sweet swing table taken taste teach teeth thank
theme there thick thing think third those three threw throw tiger tight timer
tired title toast today token topic total touch tough tower track trade train
treat trend trial tribe trick tried truck truly trust truth twice uncle under
union unity until upper upset urban usage usual valid value video virus visit
vital vivid voice waste watch water wheel where which while white whole whose
woman world worry worse worst worth would wound write wrong wrote yield young
youth zebra
`;

const EXTRA_RAW = `
aback abbey abort acorn adieu adobe aeons afoot aglow aisle algae alien alley
allot aloft aloud amber amble amiss ample angel ankle annex antic anvil aorta
apron arbor ardor aroma arson ashen askew atoll attic avert awash awful axiom
bagel banjo barge baron basil batch bathe baton bayou beady beard beast befit
beget belch belle berry bigot bilge binge bingo bison blaze bleak bleat bliss
bloat bloke bluff blunt blurb blurt blush boast bongo bonus booze bough boxer
brawn briar bribe brine brink brisk broil broom broth brute buddy budge buggy
bugle bulge bully bunch bunny burly burnt burst bushy cacao cadet camel canal
canoe caper cargo carol cater cedar champ chant cheek cheer chili chime chirp
choir chord chunk cider cigar cinch civic clang clank clasp cleat cleft cliff
cling cloak clown cluck coral corny couch cough coupe cramp crate crave crawl
craze crazy creak creek crepe crest crisp croak crumb crust crypt cubic cumin
cyber dairy daisy dandy decal decay decoy deity delta denim dense depot diary
digit diner disco ditch ditty diver dodge dogma dolly donor doubt dough dowdy
dowel drain drake drape drawl dread dryer duchy dwarf dwell eagle easel ebony
edict eerie elbow elder elope elude ember emcee enact epoch epoxy equip erase
erode essay ether ethic evade evoke exalt excel exert exile expel fable facet
fairy fancy farce feast feign ferry fetch fever fiery filth finch fishy fizzy
fjord flair flank fleck flick fling flint flirt flock flood flora floss flunk
flute foamy foggy folly foyer frail freak friar frill frisk froze fudge fungi
furry fussy fuzzy gamer gauge gaunt gauze gecko genre ghost girth gizmo gland
glare gleam glide glint gloom gloss glove gnome goose gorge gouge gourd gravy
graze greed greet grief grill grimy groan groom grope grout growl gruel gruff
gully gumbo guppy gusto habit haiku hairy halve handy hardy harpy haste
hatch haunt haven havoc hazel heady heist hinge hippo hoard hobby hoist homer
hound hover howdy humid hunch hurry husky hutch hydro hyena igloo inept inlet
irony itchy ivory jaunt jazzy jelly jerky jetty jewel jiffy jolly joust jumbo
kayak kebab khaki kiosk kitty knack knead kneel knelt knock koala kudos lager
lance lanky lapel lapse latch lathe leafy leash ledge leech lilac limbo linen
liner llama lobby lodge lofty lorry lotus lousy lover lunar lunge lusty lyric
macho mango mania manor maple marsh mason matey mauve melon mercy merit merry
midst mimic mince mirth miser moist molar money moose morph mossy motel motto
mound mourn mover mucky muddy mulch mummy munch mural murky mushy musty nacho
nanny nasal nasty naval needy neigh nerdy nifty ninja noble nomad notch nudge
nutty nylon oasis occur odder onset opera optic orbit organ otter ounce outdo
ovary oxide ozone paddy pagan pansy papal parka pasta paste patio pause peach
pecan pedal penne perch peril perky pesky petal petty phony pinch pixel pizza
plaza pleat plumb plume plush poker polar polka pooch porch poser potty pouch
prawn prism probe prong prune psalm pudgy puffy pulse punch pupil puppy purse
quack qualm quart quail query quest quill quirk quota quote rabbi radar radix
rainy rajah rally ranch rapid raspy raven rayon razor rebel recap reign relic
remix repay rerun resin retro rhino rhyme rider ridge rifle rigid rinse ripen
risky rival roast robin rocky rodeo rogue roomy roost rouge rowdy ruddy rugby
rumba rumor runny rusty saint salsa salty sandy satin sauce sauna savor savvy
scald scalp scaly scant scarf scary scoff scold scone scoop scorn scout scowl
scrap scrub sedan seize serum setup shack shady shaft shard shawl shear shied
shiny shore showy shrub shrug shush siege sigma silky silly sinew siren sixth
skate skier skimp skirt skulk skull skunk slack slain slang slant slate sleek
sleet slept slick slime slimy sling slosh sloth slump slung slunk slurp smack
smash smear smirk smith smock snack snail snake snare sneak sniff snore snort
snout snowy soapy sober solar sonic sooth soupy spade spank spark spawn spear
speck spell spicy spiel spike spill spine spiny spite splat spoil spoof spook
spool spoon spore spout spray spree sprig spunk squad squat squid stack stain
stale stalk stall stamp stank stark stash steak steep steer stern stiff sting
stink stint stomp stool stoop stork stout stove strap straw stray strut stump
stung stunk stunt suave sulky surge surly sushi swamp swarm swear sweat sweep
swell swept swift swine swirl swoop sword swore sworn syrup taboo tacky taffy
talon tango tangy tapir tardy tarot taunt tawny teary tease tempo tenor tense
tepid thief thigh thorn thumb thump tiara tidal tilde timid tipsy toady
tonic tooth topaz torch torso totem toxic trace trail trait tramp trash trawl
tread triad tripe trite troll troop trout truce tulip tumor tuner tunic tweak
tweed twang twirl twist udder ulcer ultra umbra unfit unify unlit unzip usher
utter vague valor valve vapor vault vegan venom venue verge verse vigor vinyl
viola viper visor vista vocal vodka vogue voter vouch vowel wacky wafer wager
wagon waltz weary weave wedge weird whale wheat whiff whirl whisk widen widow
width wield wimpy wince winch windy wiser witty woken woozy wordy wring wrist
yacht yearn yeast yodel yummy zesty zippy zonal
react brake glade pluck brine crate slate stare irate
`;

/** Split a whitespace-separated block into a de-duplicated array. */
function parse(raw) {
  return [...new Set(raw.trim().split(/\s+/))];
}

/** Words that can be the daily answer, in a fixed order (do not re-sort). */
export const ANSWERS = Object.freeze(parse(ANSWERS_RAW));

/** Every word accepted as a guess. A Set gives O(1) lookups. */
export const VALID_GUESSES = new Set([...ANSWERS, ...parse(EXTRA_RAW)]);

/** True if `word` (any case) is in the dictionary. */
export function isValidWord(word) {
  return VALID_GUESSES.has(word.toLowerCase());
}
