from spell.lang.constants import YES_NO
from spell.lang.functions import Prompt
from spell.lang.modifiers import Type

answer = Prompt("Complete the simulator checkout?", {Type: YES_NO})
assert answer is True
