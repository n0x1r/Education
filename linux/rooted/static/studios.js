'use strict';

// Loaded before app.js safely: root helpers and DOM are accessed only on invocation.
async function studiosView(selected) {
  const currentRoute = routeVersion;
  const studio = ['permissions', 'pipeline', 'network'].includes(selected) ? selected : 'permissions';
  let manifest;
  try {
    manifest = await api('studios');
  } catch (error) {
    if (routeVersion === currentRoute) main.innerHTML = `<section class="panel"><h1>The studio could not load.</h1><p>${esc(error.message)}</p></section>`;
    return;
  }
  if (routeVersion !== currentRoute) return;
  const definition = manifest.studios.find(item => item.id === studio);
  if (!definition) return;
  const state = { sequence: 0, response: null, selectedStage: 0, selectedStep: 'dns', timer: null };
  main.innerHTML = `
    <div id="rooted-studios">
      <div class="page-heading">
        <div><div class="eyebrow">Predict · change one thing · explain the difference</div><h1>See the idea in motion.</h1><p>Hands-on workbenches that turn commands and networks into something you can inspect.</p></div>
        <span class="badge green">Calculated in Python</span>
      </div>
      <nav class="studio-tabs reference-tabs" aria-label="Explanatory studios">
        ${manifest.studios.map(item => `<a class="button ${item.id === studio ? '' : 'secondary'} small" href="#/studios/${esc(item.id)}" ${item.id === studio ? 'aria-current="page"' : ''}>${esc(item.title)}</a>`).join('')}
      </nav>
      <div class="studio-layout">
        <section class="panel studio-controls">
          <h2>${esc(definition.title)}</h2><p class="study-plan">${esc(definition.description)}</p>
          <form id="studio-controls-form">
            ${rootedStudioControls(studio, definition.defaults, manifest)}
            <div class="studio-prediction" id="studio-prediction"><p>Preparing your prediction…</p></div>
            <div class="button-row"><button type="submit" class="button" id="studio-predict-button" disabled>Check my prediction & reveal</button></div>
          </form>
          <p class="studio-footnote">Change a control to begin a new experiment. Predictions are formative practice; they do not alter course completion.</p>
        </section>
        <section class="panel studio-results" id="studio-results" aria-live="polite"><p>Preparing this experiment…</p></section>
      </div>
      <div class="callout"><div><h3>Make the result stick.</h3><p>After revealing a result, change one control and predict again. Say which step changed and why.</p></div><a class="button secondary small" href="#/labs">Apply it in Lab Studio</a></div>
      <p class="studio-footnote">${esc(manifest.environment_note)}</p>
    </div>`;
  const container = $('#rooted-studios');
  const form = $('#studio-controls-form', container);
  const results = $('#studio-results', container);
  const prediction = $('#studio-prediction', container);
  const button = $('#studio-predict-button', container);
  const active = () => container.isConnected && routeVersion === currentRoute;

  function draw(response) {
    if (!active()) return;
    const previousAnswer = form.elements.namedItem('prediction')?.value || '';
    const question = response.question;
    prediction.innerHTML = `<p id="studio-question-text">${esc(question.prompt)}</p><label class="concept-label" for="studio-prediction-input">${esc(question.label)}</label>${question.type === 'choice'
      ? `<select class="filter-input" id="studio-prediction-input" name="prediction" required aria-describedby="studio-question-text"><option value="">Choose your prediction</option>${question.choices.map(choice => `<option value="${esc(choice.value)}" ${previousAnswer === choice.value ? 'selected' : ''}>${esc(choice.label)}</option>`).join('')}</select>`
      : `<input class="filter-input" id="studio-prediction-input" name="prediction" type="text" inputmode="numeric" maxlength="${question.type === 'mode' ? 3 : 8}" pattern="${question.type === 'mode' ? '[0-7]{3}' : '[0-9]+'}" placeholder="${esc(question.placeholder || '')}" value="${esc(previousAnswer)}" required aria-describedby="studio-question-text">`}`;
    if (!response.revealed) {
      results.innerHTML = `<div class="eyebrow">Before the reveal</div><h2>Make a prediction first.</h2><p class="study-plan">Use the controls to reason through the result, then check your prediction. A mistaken prediction is a useful place to learn.</p>${studio === 'network' ? rootedNetworkDiagram(manifest.network_steps, state.selectedStep, null) + rootedNetworkRole(manifest.network_steps.find(step => step.id === state.selectedStep)) : rootedStudioPreview(studio)}<p class="studio-footnote">Your configuration stays in this page. No real file or network state changes.</p>`;
    } else {
      const review = response.prediction;
      const answerLabel = question.type === 'choice' ? question.choices.find(choice => choice.value === review.expected)?.label || review.expected : review.expected;
      results.innerHTML = `<div class="studio-feedback" data-correct="${review.correct}"><h2>${review.correct ? 'Your prediction matches.' : 'A useful difference to notice.'}</h2><p>${review.correct ? '✓' : '↺'} Expected: <strong>${esc(answerLabel)}</strong>. ${esc(review.explanation)}</p></div>${studio === 'permissions' ? rootedPermissionsResult(response.result) : studio === 'pipeline' ? rootedPipelineResult(response.result, state.selectedStage) : rootedNetworkResult(response.result, state.selectedStep)}`;
    }
  }

  async function request(action) {
    const requestId = ++state.sequence;
    const body = { studio, action, ...rootedStudioConfiguration(form, studio) };
    if (action === 'predict') body.prediction = form.elements.namedItem('prediction')?.value || '';
    button.disabled = true;
    button.textContent = action === 'predict' ? 'Checking your prediction…' : 'Preparing experiment…';
    try {
      const response = await api('studios', body);
      if (!active() || requestId !== state.sequence) return;
      state.response = response;
      draw(response);
    } catch (error) {
      if (!active() || requestId !== state.sequence) return;
      results.innerHTML = `<div role="alert"><h2>Adjust the input and try again.</h2><p>${esc(error.message)}</p></div>`;
    } finally {
      if (active() && requestId === state.sequence) {
        button.disabled = false;
        button.textContent = 'Check my prediction & reveal';
      }
    }
  }

  form.addEventListener('input', event => {
    if (!event.target.hasAttribute('data-studio-config')) return;
    clearTimeout(state.timer);
    state.sequence += 1; // Invalidate in-flight responses before a debounce starts.
    state.response = null;
    state.selectedStage = 0;
    const answer = form.elements.namedItem('prediction');
    if (answer) answer.value = '';
    button.disabled = true;
    results.innerHTML = '<h2>Your experiment changed.</h2><p>Preparing a fresh prediction for this configuration…</p>';
    state.timer = setTimeout(() => { if (active()) request('preview'); }, 180);
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    event.stopPropagation();
    clearTimeout(state.timer);
    if (form.reportValidity()) request('predict');
  });
  container.addEventListener('click', event => {
    const stage = event.target.closest('[data-studio-stage]');
    if (stage && active() && state.response?.revealed && studio === 'pipeline') {
      state.selectedStage = Number(stage.dataset.studioStage);
      draw(state.response);
      $('#studio-stage-detail', container)?.focus({preventScroll: true});
    }
    const step = event.target.closest('[data-studio-step]');
    if (step && active() && studio === 'network') {
      state.selectedStep = step.dataset.studioStep;
      form.elements.namedItem('step').value = state.selectedStep;
      if (state.response) draw(state.response);
    }
  });
  await request('preview');
}

function rootedStudioControls(studio, defaults, manifest) {
  if (studio === 'permissions') {
    return `<label class="concept-label" for="studio-resource">What kind of item?</label><select class="filter-input" id="studio-resource" name="resource" data-studio-config><option value="file">Regular file</option><option value="directory">Directory</option></select><div class="studio-permissions">${['owner','group','other'].map(group => `<fieldset class="studio-permission-group"><legend>${esc(group[0].toUpperCase() + group.slice(1))}</legend>${[['read','Read','r','4'],['write','Write','w','2'],['execute','Execute / traverse','x','1']].map(([right,label,letter,value]) => `<label class="studio-choice"><input type="checkbox" name="${group}-${right}" data-studio-config ${defaults.permissions[group][right] ? 'checked' : ''}><span>${esc(label)} <small>(${letter} = ${value})</small></span></label>`).join('')}</fieldset>`).join('')}</div><p class="studio-footnote">Three classes, three bits each. Add each class separately before writing its digit.</p>`;
  }
  if (studio === 'pipeline') {
    return `<label class="concept-label" for="studio-input">Input text — including its final newline</label><textarea class="notes" id="studio-input" name="input" maxlength="8000" rows="8" spellcheck="false" data-studio-config>${esc(defaults.input)}</textarea><fieldset class="studio-permission-group"><legend>Choose your text stages</legend><label class="studio-choice"><input type="checkbox" name="filter" checked data-studio-config>Filter matching records</label><label class="concept-label" for="studio-pattern">Literal text to match (grep -F)</label><input class="filter-input" id="studio-pattern" name="pattern" maxlength="128" value="${esc(defaults.pattern)}" data-studio-config><label class="studio-choice"><input type="checkbox" name="ignore_case" data-studio-config>Ignore case</label><label class="studio-choice"><input type="checkbox" name="invert" data-studio-config>Select nonmatching records</label>${[['sort','Sort records'],['unique','Remove adjacent duplicates (uniq)'],['count','Count newline characters (wc -l)']].map(([name,label]) => `<label class="studio-choice"><input type="checkbox" name="${name}" data-studio-config>${esc(label)}</label>`).join('')}</fieldset><label class="concept-label" for="studio-destination">Send the last stage to</label><select class="filter-input" id="studio-destination" name="destination" data-studio-config><option value="terminal">Terminal output</option><option value="file">Virtual report.txt using &gt;</option></select>`;
  }
  return `<label class="concept-label" for="studio-scenario">Choose a request scenario</label><select class="filter-input" id="studio-scenario" name="scenario" data-studio-config>${manifest.scenarios.map(scenario => `<option value="${esc(scenario.id)}">${esc(scenario.title)}</option>`).join('')}</select><input type="hidden" name="step" value="dns"><p class="study-plan">Click a stage in the journey to inspect its role. Predict the layer behind the symptom, then reveal the modeled exchange.</p>`;
}

function rootedStudioConfiguration(form, studio) {
  const checked = name => form.elements.namedItem(name).checked;
  const value = name => form.elements.namedItem(name).value;
  if (studio === 'permissions') {
    const permissions = {};
    for (const group of ['owner','group','other']) {
      permissions[group] = {};
      for (const right of ['read','write','execute']) permissions[group][right] = checked(`${group}-${right}`);
    }
    return {resource: value('resource'), permissions};
  }
  if (studio === 'pipeline') {
    const config = {input: value('input'),pattern: value('pattern'),destination: value('destination')};
    for (const name of ['filter','ignore_case','invert','sort','unique','count']) config[name] = checked(name);
    return config;
  }
  return {scenario: value('scenario'), step: value('step')};
}

function rootedStudioPreview(studio) {
  if (studio === 'permissions') return `<div class="studio-steps" aria-label="Permission calculation"><span class="badge">Owner: 4 + 2 + 1</span><span aria-hidden="true">→</span><span class="badge">Group: 4 + 2 + 1</span><span aria-hidden="true">→</span><span class="badge">Other: 4 + 2 + 1</span></div><p class="studio-footnote">Include only checked values in each sum. The same bits have different meanings on a file and directory.</p>`;
  return `<div class="studio-steps" aria-label="Pipeline direction"><span class="badge">Input bytes</span><span aria-hidden="true">→</span><span class="badge">Selected transformations</span><span aria-hidden="true">→</span><span class="badge">Output bytes</span></div><p class="studio-footnote">uniq compares adjacent records. A final line without a newline matters when you count with wc -l.</p>`;
}

function rootedPermissionsResult(result) {
  return `<div class="studio-mode"><div><span class="eyebrow">Octal mode</span><strong>${esc(result.mode)}</strong></div><div><span class="eyebrow">Symbolic mode</span><code>${esc(result.symbolic)}</code></div></div><pre><code>${esc(result.command)}</code></pre><div class="studio-permissions">${result.groups.map(group => `<section class="studio-permission-group"><h3>${esc(group.group[0].toUpperCase() + group.group.slice(1))}</h3><p><strong>${group.digit}</strong> · <code>${esc(group.symbolic)}</code></p><ul>${group.actions.map(action => `<li>${esc(action)}</li>`).join('')}</ul></section>`).join('')}</div><div class="studio-role"><h3>${result.resource === 'file' ? 'File bits concern content and execution' : 'Directory bits concern names and traversal'}</h3><p>${esc(result.resource_explanation)}</p></div><p class="studio-footnote">${esc(result.caveat)}</p>`;
}

function rootedPipelineResult(result, selectedStage) {
  const index = Math.min(Math.max(0, selectedStage), result.stages.length - 1);
  const stage = result.stages[index];
  return `<h3>Follow the stream</h3><p class="study-plan">Click a stage to inspect the bytes it receives and produces.</p><div class="studio-steps" aria-label="Pipeline stages">${result.stages.map((item,i) => `${i ? '<span class="studio-connector" aria-hidden="true">→</span>' : ''}<button type="button" class="studio-network-step ${index === i ? 'active' : ''}" data-studio-stage="${i}" aria-pressed="${index === i}"><strong>${esc(item.command)}</strong><small>${esc(item.title)}</small></button>`).join('')}<span class="studio-connector" aria-hidden="true">${result.destination === 'file' ? '>' : '→'}</span><span class="badge">${result.destination === 'file' ? 'report.txt' : 'Terminal'}</span></div><pre><code>${esc(result.command)}</code></pre><section class="studio-stage-detail" id="studio-stage-detail" tabindex="-1"><h3>${esc(stage.title)}</h3><p class="study-plan">${esc(stage.explanation)}</p><div class="studio-stage-io"><div><h3>Input <span class="badge">${stage.input_bytes} bytes · ${stage.input_newlines} newlines</span></h3><pre>${esc(stage.input || '[empty stream]')}</pre></div><div><h3>Output <span class="badge">${stage.output_bytes} bytes · ${stage.output_newlines} newlines</span></h3><pre>${esc(stage.output || '[empty stream]')}</pre></div></div></section><div class="studio-role"><h3>${result.destination === 'file' ? 'Redirection writes a destination' : 'Pipes carry a stream between stages'}</h3><p>${esc(result.explanation)}</p>${result.virtual_file ? `<h3>Virtual report.txt contents</h3><pre>${esc(result.virtual_file.contents || '[empty file]')}</pre><p class="study-plan">Terminal stdout is empty because it was redirected.</p>` : `<h3>Final terminal output</h3><pre>${esc(result.terminal_output || '[empty stream]')}</pre>`}</div><p class="studio-footnote">${esc(result.caveat)}</p>`;
}

function rootedNetworkDiagram(steps, selectedStep, result) {
  return `<div class="studio-steps" aria-label="HTTPS request journey">${steps.map((step,index) => `${index ? '<span class="studio-connector" aria-hidden="true">→</span>' : ''}<button type="button" class="studio-network-step ${selectedStep === step.id ? 'active' : ''}" data-studio-step="${esc(step.id)}" data-status="${esc(result ? step.status : 'unrevealed')}" aria-pressed="${selectedStep === step.id}"><strong>${esc(step.title)}</strong><small>${esc(result ? step.status : step.role)}</small></button>`).join('')}</div>`;
}

function rootedNetworkRole(step) {
  return `<section class="studio-role"><div class="eyebrow">${esc(step.layer)}</div><h3>${esc(step.role)}</h3><p>${esc(step.explanation)}</p></section>`;
}

function rootedNetworkResult(result, selectedStep) {
  const step = result.steps.find(item => item.id === selectedStep) || result.steps[0];
  return `<h3>${esc(result.scenario_title)}</h3><p class="study-plan">${esc(result.symptom)}</p>${rootedNetworkDiagram(result.steps, selectedStep, result)}${rootedNetworkRole(step)}<section class="studio-stage-detail"><h3>${step.attempted ? 'What this exchange shows' : 'Why this step is not attempted'}</h3><p>${esc(step.outcome)}</p><pre>${esc(step.packet)}</pre></section><p class="studio-footnote">${esc(result.caveat)}</p>`;
}
