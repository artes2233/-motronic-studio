"""Pinned R3 Plant math only. Transport, diagnostics and preset queue are not included."""
import copy
from engine_physics import M50B25Physics

SENSORS=('ADC0','ADC2','ADC3','ADC6','MUX0','MUX1')
SOURCE_KEYS=('adc0_maf','adc2_tps','adc3_ubatt','adc6_o2','mux0_iat','mux1_raw')
rnd=lambda x:round(x,9)
LEAD=320_000
def need(ok, code):
    if not ok:
        raise ValueError(code)

class R3PlantMath:
    def __init__(self,feedback,scenario):
        self.engine=M50B25Physics(20.0);self.feedback=feedback;self.last=None;self.tokens=[];self.scenario=scenario
        self.integrated_samples=0;self.model_brake_i=0.0
        start={'demo':(950,82),'idle':(850,88),'cold':(0,8),'warm_start':(0,82),'load_decel':(850,88), 'warm_load':(900,82),
               'phase_control':(900,82),'phase_missing':(900,82),'phase_fixed_from_reset':(900,82),'cold_idle':(850,20),'bench_load_targets':(900,82)}[scenario]
        self.engine.s.rpm,self.engine.s.ect_c=start

    def advance(self,i,t_request):
        label,tps,loadpct,air,starter=self.phase(i)
        self.engine.set_controls(tps_pct=tps,load_pct=loadpct,ambient_c=air,ignition_on=True,starter_on=starter)
        tok=self.last if self.last and i-self.last['source_slot']<=8 else None
        angle=tok['display_degrees_model_input'] if tok else None
        source_tick=t_request-LEAD
        if tok: need(tok['source_response_tick']<source_tick,'CAUSAL_FEEDBACK_STRICT_TICK_ORDER')
        sim=self.engine
        bare=copy.deepcopy(sim) if tok else None
        before=sim.s.rpm
        target=int(label.rsplit('_',1)[-1]) if label.startswith('BENCH_TARGET_') else None
        brake=[]
        for _ in range(25):
            if target:
                err=sim.s.rpm-target
                self.model_brake_i=max(0.0,min(92.0,self.model_brake_i+0.005*err))
                brake_applied=max(0.0,min(95.0,self.model_brake_i+0.12*err))
                brake.append(brake_applied)
                sim.set_controls(tps_pct=tps,load_pct=brake_applied,ambient_c=air,starter_on=starter)
                if bare:bare.set_controls(tps_pct=tps,load_pct=brake_applied,ambient_c=air,starter_on=starter)
            sim.step(.01,modeled_spark_override=angle)
            if bare:bare.step(.01)
        self.integrated_samples+=1
        raw0=sim.to_vm_raw()
        raw={ch:raw0[k] for ch,k in zip(SENSORS,SOURCE_KEYS)}
        st=sim.s
        row={'slot':i,'scheduled_model_input_tick':source_tick,'plant_model_time_s':round(st.time_s,2),
             'requested_phase':label,'model_controls':{'throttle_percent':tps,'load_percent':loadpct,'intake_ambient_model_c':air,'starter':starter},
             'model_rpm_before':rnd(before),'model_rpm_after':rnd(st.rpm),
              'model_rpm_milli_to_crank':round(st.rpm*1000),
             'phase_input_enabled':not (self.scenario=='phase_missing' and 36<=i<72),
             'reference_phase_clock_fixture':self.scenario=='phase_fixed_from_reset',
             'model_test_bench_brake':{'target_model_rpm':target,'actual_toy_brake_avg_percent':rnd(sum(brake)/len(brake)),
                  'actual_toy_brake_last_percent':rnd(brake[-1])} if brake else None,
             'raw_virtual_analog_inputs':raw,
             'plant_estimates':{'torque_spark_deg':rnd(st.spark_deg),'ect_model_c':rnd(st.ect_c),'airflow_model_g_s':rnd(st.maf_gs),
              'lmm_sensor_model_v':rnd(st.maf_v),'dkp_sensor_model_v':rnd(st.tps_v),
              'battery_model_v':rnd(st.ubatt_v),'o2_sensor_model_v':rnd(st.o2_v),'afr_model':rnd(st.afr),
              'injector_model_only_ms':rnd(st.inj_ms),'fuel_cut_formula':st.fuel_cut,'running_formula':st.running,
              'iacv_estimate_percent':rnd(st.iacv_pct),'dwell_estimate_ms':rnd(st.dwell_ms)},
             'feedback':None}
        if tok:
            row['feedback']={**tok,'model_rpm_same_input_without_override':rnd(bare.s.rpm),
                  'same_input_one_step_rpm_difference':rnd(st.rpm-bare.s.rpm),
                  'model_spark_without_override':rnd(bare.s.spark_deg)}
        self.tokens.append(row)
        return row
