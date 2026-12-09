#!/bin/bash
# Targeted validation of the acceptance-tool fixes; everything runs from the caller's OWN environment.
set -u
H=fbf1963d821d709f4006f5a875fad1711d39d0a3; W=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated; E=/var/lib/ai-agents/claude/aa-pr1-accept; O=/tmp/aa-claude-int/logs/tools-$H; mkdir -p $O; export TZ=Asia/Shanghai
PF=$HOME/.aa-int-secrets/pgpass-aa_joint-copy
echo "head=$H start=$(date -Is) host=$(hostname) user=$(id -un)" > $O/meta
adm(){ n=$1; lim=$2; shift 2; timeout -k 30 $((lim+900)) ai-ssh arm "aa-task-run --class heavy -- timeout -k 30 $lim $*" > $O/$n.log 2>&1; echo "$n exit=$?" >> $O/meta; }
adm env-build 1800 bash $W/experiments/pr1_integrated/build_accept_env.sh build $H $E
bash $W/experiments/pr1_integrated/build_accept_env.sh verify $E > $O/env-verify.log 2>&1; echo "env-verify exit=$?" >> $O/meta
cp $E/env.json $O/env.json
timeout 600 ai-ssh arm "AA_JOINT_PGPASSFILE=$PF bash $E/checkout/experiments/pr1_integrated/arm_readiness.sh $H $E" > $O/arm-readiness.log 2>&1; echo "arm-readiness exit=$?" >> $O/meta
adm joint-tests 1200 env TMPDIR=$HOME/pyt sh -c "'cd $E/checkout && exec $E/venv-experiments/bin/python -m pytest -q -p no:cacheprovider --basetemp=$HOME/pyt/tools-$$ experiments/a8_joint_acceptance'"
X="AA_JOINT_TRANSPORT=ai-ssh AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ADMISSION=aa-task-run AA_JOINT_ORACLE_ROOT=$E/checkout AA_JOINT_TEST_DATABASE=aa_joint_test_int AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 AA_JOINT_PG_USER=aa_joint AA_JOINT_PGPASSFILE=$PF AA_JOINT_REDIS_PORT=56502 AA_JOINT_SERVER_PYTHON=$E/venv-server/bin/python AA_JOINT_CONNECTOR_PYTHON=$E/venv-connector/bin/python"
mkdir -p $O/oracle $O/files
(cd $E/checkout && env $X timeout 2400 python3 -I experiments/a8_joint_acceptance/claude_r1_oracle.py --receipt $O/oracle/receipt-oracle.json > $O/oracle-executor.log 2>&1); echo "oracle-executor exit=$?" >> $O/meta
(cd $E/checkout && env $X timeout 2400 python3 -I experiments/a8_joint_acceptance/claude_a12_files.py --receipt $O/files/receipt-files.json > $O/files-executor.log 2>&1); echo "files-executor exit=$? (a12 FAIL by design off Windows)" >> $O/meta
timeout 300 ai-ssh arm "cd $E/checkout && env $X AA_JOINT_TRANSPORT=local python3 -m experiments.a8_joint_acceptance.runner --oracle-preflight --output $O/gate" > $O/gate.log 2>&1; echo "gate exit=$? (expected 2: DSH review commits pending)" >> $O/meta
echo "end=$(date -Is)" >> $O/meta
cd $O && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
