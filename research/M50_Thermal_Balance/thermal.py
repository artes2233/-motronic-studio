from collections import defaultdict
class Heat:
 def __init__(self,ambient,reject=1.):
  self.ambient=ambient;self.reject=reject;self.c=(72000.,31500.,9800.);self.t=[ambient]*3;self.q=defaultdict(float);self.aperture=0.
 def step(self,fuel,shaft,friction,dt):
  b,c,o=self.t; amb=self.ambient; r=self.reject
  self.aperture+=(max(0.,min(1.,(c-80.)/10.))-self.aperture)*dt/8.
  bc=290*(b-c)*dt;bo=105*(b-o)*dt;oc=22*(o-c)*dt
  rad=260*r*self.aperture*(c-amb)*dt
  lb=9*r*(b-amb)*dt;lo=4.5*r*(o-amb)*dt;lc=4*r*(c-amb)*dt+rad
  wall=.23*fuel;fb=.4*friction;fo=.5*friction
  self.t=[T+e/k for T,e,k in zip(self.t,(wall+fb-bc-bo-lb,bc+oc-lc,bo+fo-oc-lo),self.c)]
  for key,val in dict(fuel=fuel,shaft=shaft,wall=wall,fracMisc=fuel-shaft-wall,fricBlock=fb,fricOil=fo,reject=lb+lo+lc,rad=rad).items():self.q[key]+=val
 def ledger(self):
  h=sum(k*(t-self.ambient) for k,t in zip(self.c,self.t))
  return dict(q=dict(self.q),t=self.t[:],thermostat=self.aperture,stored=h,residual=h+self.q['reject']-self.q['wall']-self.q['fricBlock']-self.q['fricOil'])
