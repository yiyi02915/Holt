import hashlib, pathlib, inspect
from voice import talk, engine
from basevoice import talk as old_talk,engine as old_engine
for mod,expected in [(talk,'6529c951459b67d220df6e8d8f1c03ff1389ecef37950df3db1a5fabaf4f3c95'),
                     (engine,'89ef819e983baa3cfadf38b641a5ac772fc08fe99cc4c7980f75f250e0fc7e46'),
                     (old_talk,'16a98fe2597a8a7324bfb5c23cb9fe028c0c50b2fa1d94230f501385b496fcac'),
                     (old_engine,'920990926599e19c4efd986d299114739707641841e4cbfa679f96cc120aa36c')]:
 actual=hashlib.sha256(pathlib.Path(mod.__file__).read_bytes()).hexdigest()
 print(mod.__name__,actual,flush=True)
 assert actual==expected
assert 'dismiss_active' in talk.TalkSession.answer.__code__.co_names
assert 'dismiss_active' not in old_talk.TalkSession.answer.__code__.co_names
assert 'retry_overlap' in talk.TalkSession.decode.__code__.co_varnames
import sessionsV2
