# cards.R -- a 52-card deck, poker hand classification, and exact odds.
#
# Cards are encoded as integers 1..52 so dealing is just sample.int(52, k).
# rank = ((card - 1) %% 13) + 2   -> 2..14 (11=J, 12=Q, 13=K, 14=A)
# suit = ((card - 1) %/% 13) + 1  -> 1..4  (clubs, diamonds, hearts, spades)

RANK_LABELS <- c(as.character(2:10), "J", "Q", "K", "A")
SUIT_LABELS <- c("c", "d", "h", "s")

HAND_CATEGORIES <- c(
  "Straight flush", "Four of a kind", "Full house", "Flush", "Straight",
  "Three of a kind", "Two pair", "One pair", "High card"
)

card_rank <- function(card) ((card - 1L) %% 13L) + 2L
card_suit <- function(card) ((card - 1L) %/% 13L) + 1L

#' Human-readable label for cards, e.g. 52 -> "As", 1 -> "2c".
card_label <- function(card) {
  paste0(RANK_LABELS[card_rank(card) - 1L], SUIT_LABELS[card_suit(card)])
}

#' Parse labels like "As", "10h", "Td" back into card integers.
parse_cards <- function(labels) {
  labels <- sub("^[Tt]", "10", labels)
  rank_str <- toupper(substr(labels, 1, nchar(labels) - 1))
  suit_str <- tolower(substr(labels, nchar(labels), nchar(labels)))
  rank <- match(rank_str, RANK_LABELS) + 1L
  suit <- match(suit_str, SUIT_LABELS)
  if (anyNA(rank) || anyNA(suit)) stop("invalid card label(s): ",
                                       paste(labels[is.na(rank) | is.na(suit)], collapse = ", "))
  (suit - 1L) * 13L + (rank - 1L)
}

#' Deal `n_hands` hands of `hand_size` cards each from one shuffled deck.
#' @return integer matrix, one hand per row
deal <- function(n_hands = 1, hand_size = 5) {
  stopifnot(n_hands * hand_size <= 52)
  matrix(sample.int(52L, n_hands * hand_size), nrow = n_hands, byrow = TRUE)
}

#' Classify a 5-card poker hand into one of HAND_CATEGORIES.
#'
#' The trick is to look at the multiset of rank counts: sorted descending,
#' (4,1) is quads, (3,2) a full house, (3,1,1) trips, (2,2,1) two pair,
#' (2,1,1,1) one pair. Only all-distinct ranks can be straights or high card.
classify_hand <- function(hand) {
  stopifnot(length(hand) == 5, !anyDuplicated(hand))
  ranks <- card_rank(hand)
  suits <- card_suit(hand)
  counts <- sort(tabulate(ranks, nbins = 14), decreasing = TRUE)
  counts <- counts[counts > 0]
  is_flush <- length(unique(suits)) == 1
  u <- sort(unique(ranks))
  # A-2-3-4-5 ("wheel") is the only straight where the ace plays low.
  is_straight <- length(u) == 5 &&
    (u[5] - u[1] == 4 || identical(u, c(2L, 3L, 4L, 5L, 14L)))

  if (is_straight && is_flush) return("Straight flush")
  if (counts[1] == 4) return("Four of a kind")
  if (counts[1] == 3 && counts[2] == 2) return("Full house")
  if (is_flush) return("Flush")
  if (is_straight) return("Straight")
  if (counts[1] == 3) return("Three of a kind")
  if (counts[1] == 2 && counts[2] == 2) return("Two pair")
  if (counts[1] == 2) return("One pair")
  "High card"
}

#' Exact probability of each 5-card hand category via combinatorics.
#'
#' Each count is a product of binomial coefficients choosing ranks, then
#' suits; dividing by C(52,5) = 2,598,960 gives probabilities.
poker_exact <- function() {
  ch <- choose
  counts <- c(
    "Straight flush"  = 10 * 4,
    "Four of a kind"  = 13 * ch(12, 1) * 4,
    "Full house"      = 13 * ch(4, 3) * 12 * ch(4, 2),
    "Flush"           = ch(13, 5) * 4 - 10 * 4,
    "Straight"        = 10 * 4^5 - 10 * 4,
    "Three of a kind" = 13 * ch(4, 3) * ch(12, 2) * 4^2,
    "Two pair"        = ch(13, 2) * ch(4, 2)^2 * 11 * 4,
    "One pair"        = 13 * ch(4, 2) * ch(12, 3) * 4^3,
    "High card"       = (ch(13, 5) - 10) * (4^5 - 4)
  )
  counts / ch(52, 5)
}

#' Simulated relative frequency of each hand category over `n_hands` deals.
poker_sim <- function(n_hands) {
  cats <- vapply(seq_len(n_hands), function(i) classify_hand(deal(1, 5)[1, ]),
                 character(1))
  freq <- table(factor(cats, levels = HAND_CATEGORIES)) / n_hands
  stats::setNames(as.numeric(freq), HAND_CATEGORIES)
}

#' P(the top `k` cards of a shuffled deck are all aces) -- hypergeometric.
top_aces_exact <- function(k = 2) choose(4, k) / choose(52, k)

top_aces_sim <- function(trials, k = 2) {
  hits <- vapply(seq_len(trials),
                 function(i) all(card_rank(sample.int(52L, k)) == 14L),
                 logical(1))
  mc_summary(hits, exact = top_aces_exact(k))
}
