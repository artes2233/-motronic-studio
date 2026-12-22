"""Experimental warm-idle rotor and two-coil IAC (virtual only, not M50 calibration)."""
from dataclasses import dataclass
from math import exp, pi, sqrt

@dataclass
class Rotor:
    rpm: float = 840.
    position: float = .5
    air_kg_h: float = 12.3

    def step(self, duty_difference, reference, polarity, external_nm, dt=.04):
        """One completed virtual output window controls the next modeled input."""
        if not (-1 <= duty_difference <= 1 and -1 <= reference <= 1 and
                polarity in (-1,0,1) and 0 <= external_nm <= 8 and dt == .04):
            raise ValueError('not the admitted bench envelope')
        # Both windings act in opposition. Their unknown physical scale and pin
        # orientation are tested as hypotheses, not asserted as hardware facts.
        target=min(1.,max(0.,.5+polarity*.85*(duty_difference-reference)))
        self.position += (target-self.position)*(1-exp(-dt/.18))
        s=self.rpm/840.
        bypass_target=(5.+14.6*self.position)*sqrt(max(.0,s))
        self.air_kg_h+=(bypass_target-self.air_kg_h)*(1-exp(-dt/.10))
        # Indicated torque follows air per cycle. No requested RPM feedback,
        # imposed governor, or unexplained term proportional to RPM target.
        ind=min(38.,18.*self.air_kg_h/(12.3*max(.4,s))) if s>.2 else 0.
        loss=10.+4.*s+4.*s*s
        acceleration=(ind-loss-external_nm)/.20    # N m / kg m² -> rad/s²
        self.rpm=min(1500.,max(0.,self.rpm+dt*acceleration*60/(2*pi)))
        maf_raw=max(0,min(1023,round(126+18*(self.air_kg_h-12.3))))
        return (self.rpm,maf_raw,ind,loss)
