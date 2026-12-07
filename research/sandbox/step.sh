#!/bin/bash
# step.sh <run> <q>: apply quarter q-1 (from its in.tar), prepare quarter q, pack its agent files. Run from ~/quantin.
set -e
R=data/sandbox/runs/$1; q=$2; p=$((q-1)); QQ=$(printf %02d $q); PP=$(printf %02d $p)
mkdir -p $R/q$PP/in && tar -xf $R/q$PP/in.tar -C $R/q$PP/in
python3 research/sandbox/quarter.py $1 apply $p | cut -c1-600
python3 research/sandbox/quarter.py $1 prepare $q light | cut -c1-175
tar -cf $R/q$QQ/agent.tar -C $R/q$QQ agent
