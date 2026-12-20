#!/bin/bash
set -e
for k in CFAF B20 B25; do
 case $k in CFAF) rom='../work30/Studio7951/Banks/7951 CFAF.dat';; B20) rom=$(echo ../files/M50B20_KAT*);; B25) rom=$(echo ../files/M50B25_KAT*);; esac
 for sc in 1500-32-0 3000-32-2; do
 ./vmtrace "$rom" ../work30/VM56/input6.bin ../work30/VM58/checked/$sc.csv ${k}_${sc} 1200000 0 0 16 >${k}_${sc}.stdout 2>${k}_${sc}.cal
 done
done
