from survey import *
PRG=np.frombuffer(rom[16:131088],'u1')
def layout():
 blocks=PRG[0x6048:0x6f48].reshape(2,10,12,16).transpose(0,2,1,3).reshape(24,160)
 chars=PRG[0x76c8:0x78c8].reshape(128,2,2)[blocks].transpose(0,2,1,3).reshape(48,320)
 return blocks,chars
