import {spawn, execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createHash} from 'node:crypto';
import {readFileSync, realpathSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

const reviewSource = fileURLToPath(new URL('../../', import.meta.url)).replace(/\/$/, '');
const reviewPython = '/home/user/src/offmenu/.delivery/stokowski/venv/bin/python';
const reviewEntry = 'tools/delivery/stokowski_unit_review.py';
const reviewLimit = 1024 * 1024;
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
  return value;
}
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const fingerprint = value => sha(JSON.stringify(canonical(value)).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));

/** Fixed local process, instantiated only inside the authenticated owner caller.
 * reviewedCurrentUnit is out-of-band reviewed configuration, never report data.
 * Timeout/lost reply is reconciled read-only after kill/reap; no second write.
 */
async function fixedUnitReviewWriter(context) {
  context = structuredClone(context);
  if (sha(readFileSync(realpathSync(reviewPython))) !== context.python_sha256) throw Error('local_review_refused');
  const required = [reviewEntry, 'tools/delivery/integration-gateway.mjs',
    'stokowski_adapter','stokowski_worker','stokowski_prepare','stokowski_operations',
    'symphony_capacity','symphony_tasks','symphony_workspace','symphony_codex',
    'symphony_protocol','windmill_runner'].map(n=>n.includes('/')?n:`tools/delivery/${n}.py`);
  if (!/^[0-9a-f]{40}$/.test(context.source_head) ||
      required.some(n=>!context.source_sha256[n])) throw Error('local_review_refused');
  const git = async args => (await promisify(execFile)('/usr/bin/git', ['-C',reviewSource,...args], {
    env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8'},timeout:2000,maxBuffer:reviewLimit,encoding:'buffer'
  })).stdout;
  if ((await git(['rev-parse','HEAD'])).toString().trim()!==context.source_head) throw Error('local_review_refused');
  for (const [name,hash] of Object.entries(context.source_sha256)) {
    if (!/^(?:tools\/delivery|src\/offmenu\/delivery)\/[a-z0-9_./-]+$/.test(name) ||
        name.split('/').some(p=>p==='.' || p==='..') ||
        realpathSync(`${reviewSource}/${name}`)!==`${reviewSource}/${name}` ||
        sha(readFileSync(`${reviewSource}/${name}`))!==hash ||
        sha(await git(['show',`${context.source_head}:${name}`]))!==hash) throw Error('local_review_refused');
  }
  async function invoke(mode, envelope) {
    const input = JSON.stringify({mode,context,envelope});
    if (Buffer.byteLength(input) > reviewLimit) throw Error('local_review_refused');
    return await new Promise((resolve,reject)=>{
      const child = spawn(reviewPython, ['-B', `${reviewSource}/${reviewEntry}`], {
        cwd:reviewSource, shell:false, detached:true, env:{PATH:'/usr/bin:/bin', PYTHONPATH:`${reviewSource}/src`, LANG:'C.UTF-8'},
        stdio:['pipe','pipe','pipe']
      });
      let output=[], size=0, failed=false;
      const stop = () => { failed=true; try { process.kill(-child.pid,'SIGKILL'); } catch { child.kill('SIGKILL'); } };
      const timer=setTimeout(stop, 10000);
      child.stdout.on('data',chunk=>{size+=chunk.length;if(size>reviewLimit){stop();}else output.push(chunk);});
      // Drain bounded diagnostic-free child stderr without exposing it.
      child.stderr.on('data',chunk=>{size+=chunk.length;if(size>reviewLimit){stop();}});
      child.stdin.on('error',()=>{failed=true;});
      child.on('error',()=>{failed=true;});
      child.on('close',code=>{
        clearTimeout(timer);
        if(failed || code!==0) return reject(Error('local_review_uncertain'));
        try {resolve(JSON.parse(Buffer.concat(output).toString('utf8')));} catch {reject(Error('local_review_uncertain'));}
      });
      child.stdin.end(input);
    });
  }
  return async envelope => {
    const request = fingerprint({context,envelope});
    const binding = JSON.parse(readFileSync(`${context.controller_directory}/binding.json`));
    const evidence = fingerprint({issue:context.issue,unit_binding:context.unit_binding,
      integration_binding:binding,snapshot:envelope.snapshot,decision:envelope.decision,
      validation_receipt:context.validation_receipt});
    function verify(reply) {
      if (reply.request_sha256!==request || reply.issue!==context.issue ||
          reply.operation_key!==envelope.snapshot.validation.operation_key ||
          reply.source_head!==context.source_head || fingerprint(reply.unit_binding)!==fingerprint(context.unit_binding) ||
          reply.evidence_sha256!==evidence) throw Error('local_review_refused');
      return reply;
    }
    const prior=verify(await invoke('status',envelope));
    if(prior.status==='retained') return prior;
    if(prior.status!=='absent') throw Error('local_review_refused');
    try {
      const reply=verify(await invoke('write',envelope));
      if(reply.status!=='retained' || reply.evidence_sha256!==prior.evidence_sha256) throw Error('local_review_uncertain');
      return reply;
    } catch {
      // close fires only after the child has exited and pipes have closed.
      const reply=verify(await invoke('status',envelope));
      if(reply.status!=='retained' || reply.evidence_sha256!==prior.evidence_sha256) throw Error('local_review_uncertain');
      return reply;
    }
  };
}

/** Finite authenticated connector-owner gateway; never a coding-child tool.
 * Existing authenticated adapters supply observations. Persisted controller
 * intent precedes mutations; canonical readback alone certifies their effects.
 */
export async function advanceIntegration({controller, github, linear, observe, unitReviewWriter, reviewedCurrentUnit}) {
  let snapshot = await observe();
  let decision = await controller.step(snapshot);
  // Only the fresh controller qualification may cross this seam; repair and
  // reconciliation decisions never become unit verdicts. Normal flow is unchanged.
  if ((reviewedCurrentUnit || unitReviewWriter) && decision.status === 'merge-intent' &&
      decision.action?.kind === 'merge-pr' && decision.merge_effect === 'pending' &&
      decision.qualification_sha256 && !snapshot.cancel_requested &&
      !snapshot.unresolved_findings?.length && snapshot.review?.verdict === 'accept' &&
      !snapshot.review?.findings?.length) {
    try {
      // Reviewed production context binds the actual fixed process directly.
      if (reviewedCurrentUnit) unitReviewWriter = await fixedUnitReviewWriter(reviewedCurrentUnit);
      await unitReviewWriter(structuredClone({snapshot, decision}));
    } catch (error) {
      // Publication can fail, but no GitHub mutation has been attempted.
      await controller.outcome('merge', 'not-issued');
      throw error;
    }
  }
  let mergeIssued = false;
  // At most one merge and the controller's three metadata attempts. Every
  // returned metadata action is consumed here, including slow-readback retries.
  for (let used = 0; used < 4 && decision.action; used++) {
    const action = decision.action;
    if (action.kind === 'merge-pr') {
      if (mergeIssued) return await controller.outcome('merge', 'not-issued');
      let pr;
      try {
        pr = await github.getPullRequest(action.repository, action.pr_number);
      } catch (error) {
        // No mutation has been invoked. A failed read cannot create an unknown
        // merge effect. Explicit permission refusals still stop for authority.
        return await controller.outcome('merge', error.knownRefused === true ? 'refused' : 'not-issued');
      }
      if (!pr || pr.merged || pr.head_sha !== action.expected_head_sha ||
          pr.base_sha !== action.expected_base_sha || pr.base !== 'develop' ||
          pr.head !== action.expected_head_branch ||
          pr.draft !== false || pr.mergeable !== true) {
        return await controller.outcome('merge', 'not-issued');
      }
      let outcome;
      mergeIssued = true;
      try {
        const response = await github.mergePullRequest({
          repository_full_name: action.repository, pr_number: action.pr_number,
          expected_head_sha: action.expected_head_sha, merge_method: 'merge'
        });
        outcome = response.merged === true ? 'succeeded' :
          response.known_refused === true ? 'refused' : 'uncertain';
      } catch (error) {
        outcome = error.knownRefused === true ? 'refused' : 'uncertain';
      }
      await controller.outcome('merge', outcome);
    } else if (action.kind === 'update-linear') {
      let outcome;
      try {
        await linear.completeIssue(action.issue_id, {
          merge_commit_sha: action.merge_commit_sha,
          validation_operation_key: action.validation_operation_key
        });
        outcome = 'succeeded';
      } catch (error) {
        outcome = error.knownRefused === true ? 'refused' : 'uncertain';
      }
      await controller.outcome('linear', outcome);
    } else {
      // Repairs are work packets, never report-supplied executable commands.
      return decision;
    }
    decision = await controller.step(await observe());
  }
  if (decision.action?.kind === 'update-linear') {
    // Defensive bound: do not strand a newly persisted but unconsumed intent.
    return await controller.outcome('linear', 'not-issued');
  }
  return decision;
}
