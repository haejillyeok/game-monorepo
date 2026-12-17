from domains.games.registry import GameRegistry
from domains.word_chain.rules import WordChainRules

GAMES = GameRegistry(WordChainRules())
