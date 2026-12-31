/* One cylinder of the M50B25 from the closing of the intake valve to the opening of the exhaust valve: two zones, a turbulent flame from the middle of the roof
   (entrainment and burn-up after Blizard and Keck, laminar speed of petrol after Metghalchi and Keck, residual gas after Fox, heat after Woschni),
   and the knock integral of Douaud and Eyzat over the unburnt gas, for octane number 100. See spark.py. */
#include <math.h>
#define PI 3.14159265358979
static const double RG=283.;static double B=.084,S=.075,LR=.135,CR=10.; /* the M50B25; size() makes it another engine of the family */
void size(double bore,double stroke,double rod,double ratio){B=bore;S=stroke;LR=rod;CR=ratio;}
static double AP,VD,VC,RK;
static double vol(double th){double t=th*PI/180;return VC+AP*(RK*(1-cos(t))+LR-sqrt(LR*LR-RK*RK*sin(t)*sin(t)));}
static double fvol(double r,double h){double b=B/2,zl=r>b?sqrt(r*r-b*b):0,zh=r<h?r:h;if(zl>zh)zl=zh;return PI*b*b*zl+PI*(r*r*(zh-zl)-(zh*zh*zh-zl*zl*zl)/3);}
static double farea(double r,double h){double b=B/2,zl=r>b?sqrt(r*r-b*b):0,zh=r<h?r:h;return zh>zl?2*PI*r*(zh-zl):0;}
/* P: 0 turbulence / piston speed, 1 size of the kernel m, 2 eddies, 3 heat, 4 charge K, 5 walls K, 6 overlap deg/m, 7 share burnt, 8 IVC, 9 EVO, 10 step
   out, 8 per point: work bar, angles of 10, 50 and 90 % burnt, highest pressure bar, knock integral, residual gas, hottest unburnt gas K */
void run(int n,const double*rpm,const double*load,const double*adv,const double*lam,const double*P,double*out){
 AP=PI*B*B/4;VD=AP*S;VC=VD/(CR-1);RK=S/2;
 #pragma omp parallel for schedule(dynamic,32)
 for(int i=0;i<n;i++){
  double N=rpm[i],ph=1/lam[i],ma=load[i]*20./86.5/3600.*B*B*S/(.084*.084*.075),mf=ma*ph/14.7,Sp=2*S*N/60; /* 1 ms of load is 1/86.5 kg/h per rpm; with another stroke "load" means the same filling as in the 2.5 */
  double pi=load[i]/7.4*.98;if(pi>1)pi=1;if(pi<.2)pi=.2;double pe=1.02+.15*pow(N/6000,2)*fmin(1,load[i]/7.4);
  double xr=1.266*P[6]/(N/60)*pow(pi/pe,-.87)*sqrt(fabs(pe-pi))+.632*fmin(ph,1.2)/CR*pow(pi/pe,-.74);xr=fmin(.4,fmax(.03,xr));
  double m=(ma+mf)/(1-xr),T=((1-xr)*P[4]*1.03+xr*1050*1.18)/((1-xr)*1.03+xr*1.18);
  double st=P[10],dt=st/(6*N),V=vol(P[8]),p=m*RG*T/V,Tu=T,V1=V,p1=p,T1=T,pm=p,rho1=m/V;
  double SL0=.305-.549*(ph-1.21)*(ph-1.21),al=2.4-.271*pow(ph,3.51),be=-.357+.14*pow(ph,2.77),dl=fmax(.12,1-2.06*pow(xr,.77));
  double q=(ph<=1?mf:ma/14.7)*43.5e6*P[7]/m,mb=0,me=0,W=0,I=0,top=0,c[3]={NAN,NAN,NAN},Tum=0;
  for(double th=P[8];th<P[9]-1e-9;th+=st){
   double V0=V,V2=vol(th+st),dV=V2-V0,h=V0/AP,xb=mb/m,Tm=p*V0/(m*RG),dmb=0;if(mb==0)Tu=Tm;
   double gu=fmax(1.22,1.36-1.5e-4*(Tu-300)),g=(1-xb)*gu+xb*1.245;
   if(th+st>-adv[i]&&xb<.999){
    double past=th+st+adv[i],d=past<st?past/st*dt:dt,rho=p/(RG*Tu),SL=SL0*pow(Tu/298,al)*pow(p/101325,be)*dl,Tb=Tu+q/1500.;if(Tb>2750)Tb=2750+.25*(Tb-2750);
    double Vf=fmin(V0,((me-mb)*Tu+mb*Tb)*RG/p),lo=0,hi=.075;for(int j=0;j<22;j++){double x=.5*(lo+hi);if(fvol(x,h)>Vf)hi=x;else lo=x;}
    double r=fmax(.0015,.5*(lo+hi)),A=Vf>=V0*.9999?0:farea(r,h),up=P[0]*Sp*cbrt(rho/rho1),ue=up*(1-exp(-r/P[1]));
    double nu=3.3e-7*pow(Tu,.7)/rho,L=.2*h*P[2],tau=L*sqrt(15/fmax(15,up*L/nu))/SL;
    dmb=rho*A*SL*d+(me-mb)*(1-exp(-d/tau));me=fmin(m,me+rho*A*(ue+SL)*d);me=fmin(m,fmax(me,mb+dmb));dmb=fmin(dmb,m-mb);}
   double w=2.28*Sp+(mb>0?3.24e-3*VD*T1/(p1*V1)*fmax(0,p-pm):0),hc=P[3]*3.26*pow(B,-.2)*pow(p/1000,.8)*pow(Tm,-.55)*pow(w,.8),Aw=2.3*AP+PI*B*h,dQ=q*dmb-hc*Aw*(Tm-P[5])*dt;
   double p2=p+((g-1)*dQ-g*p*dV)/V0;p2=p+((g-1)*dQ-g*.5*(p+p2)*dV)/(.5*(V0+V2));W+=.5*(p+p2)*dV;
   if(mb+dmb>0&&xb<.97)Tu=fmax(300,Tu*pow(p2/p,(gu-1)/gu)-hc*Aw*pow(1-xb,.6667)*(Tu-P[5])*dt/((m-mb)*1150)*.6);
   pm*=pow(V0/V2,1.31);p=p2;V=V2;
   if(xb<.95){I+=dt/(17.68e-3*pow(p/101325,-1.7)*exp(3800/Tu));Tum=fmax(Tum,Tu);}
   top=fmax(top,p);double x2=(mb+dmb)/m;static const double lv[3]={.1,.5,.9};for(int j=0;j<3;j++)if(xb<lv[j]&&x2>=lv[j])c[j]=th+st*(lv[j]-xb)/(x2-xb);
   mb+=dmb;
  }
  double*o=out+8*i;o[0]=W/VD/1e5;o[1]=c[0];o[2]=c[1];o[3]=c[2];o[4]=top/1e5;o[5]=I;o[6]=xr;o[7]=Tum;
 }}
