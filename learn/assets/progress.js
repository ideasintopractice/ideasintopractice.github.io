/* Ideas Into Practice Academy — independent course progress, local browser only. */
(function () {
  const academyRoot = new URL('../', document.currentScript.src);
  const registry = {
    atlas: {
      name: 'AI-Powered Project Planning & Estimation',
      url: 'courses/ai-project-planning/index.html',
      intro: 'iip-atlas-intro-v2',
      modules: [
        'iip-atlas-module1-v1',
        'iip-atlas-module2-v1',
        'iip-atlas-module3-v1',
        'iip-atlas-module4-v1',
        'iip-atlas-module5-v1',
        'iip-atlas-module6-v1'
      ],
      published: 6,
      planned: 6,
      steps: [0, 1, 2, 3],
      lessons: ['1', '2', '3', '4']
    }
  };

  function read(key) {
    try {
      const value = JSON.parse(localStorage.getItem(key));
      return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
    } catch {
      return {};
    }
  }

  function completed(values, allowed) {
    return allowed.filter(value => Array.isArray(values) && values.includes(value));
  }

  function get(id) {
    const course = registry[id];
    if (!course) return null;

    const directory = course.url.slice(0, course.url.lastIndexOf('/') + 1);
    const intro = read(course.intro);
    const modules = course.modules.slice(0, course.published).map(read);
    const introDone = completed(intro.completed, course.steps);
    const nextStep = course.steps.find(step => !introDone.includes(step));
    const sections = [{
      completed: introDone.length,
      total: course.steps.length,
      target: directory + 'introduction/index.html?step=' + (nextStep ?? course.steps[0])
    }, ...modules.map((module, index) => {
      const lessonsDone = completed(module.completed, course.lessons);
      const assessmentDone = module.assessmentComplete === true;
      const nextLesson = course.lessons.find(lesson => !lessonsDone.includes(lesson));
      const page = nextLesson ?? (assessmentDone ? course.lessons[0] : 'assignment');
      return {
        completed: lessonsDone.length + Number(assessmentDone),
        total: course.lessons.length + 1,
        target: directory + `module-${index + 1}/index.html?page=${page}`
      };
    })];

    const count = sections.reduce((sum, section) => sum + section.completed, 0);
    const total = sections.reduce((sum, section) => sum + section.total, 0);
    const next = sections.find(section => section.completed < section.total);
    const allDone = !next;
    const hasStarted = count > 0 || intro.started === true || intro.current > 0 ||
      modules.some(module => module.started === true || (module.page && module.page !== '1'));

    return {
      sections,
      name: course.name,
      status: allDone ? 'completed' : hasStarted ? 'in-progress' : 'not-started',
      label: allDone ? 'Review Course' : hasStarted ? 'Continue Learning' : 'Start Learning',
      progress: Math.round(count / total * 100),
      completed: count,
      total,
      target: next?.target ?? course.url,
      overview: course.url,
      hasStarted,
      allDone
    };
  }

  function href(target) {
    return new URL(target, academyRoot).href;
  }

  function setResumeLink(link, progress, suffix = '') {
    link.textContent = progress.label + suffix;
    link.href = href(progress.target);
  }

  function watch(id, render) {
    const course = registry[id];
    if (!course) return;
    const update = () => render(get(id));
    update();
    window.addEventListener('pageshow', event => {
      if (event.persisted) update();
    });
    window.addEventListener('storage', event => {
      if (event.key === null || event.key === course.intro || course.modules.includes(event.key)) update();
    });
    // Storage events reach other documents. Getting Started also updates its own navigation.
    window.addEventListener('iip-progress-change', update);
  }

  // Observe only explicit milestones. The original save remains authoritative,
  // including its error handling. Never pass exercise state to analytics.
  function observeSave(save, index) {
    const course = registry.atlas;
    const key = index ? course.modules[index - 1] : course.intro;
    function snapshot(lesson) {
      const allowed = index ? course.lessons : course.steps;
      const done = completed(read(key).completed, allowed);
      const progress = get('atlas');
      const section = progress.sections[index];
      return {
        started: progress.hasStarted,
        lesson: done.includes(lesson),
        module: section.completed === section.total,
        course: progress.allDone
      };
    }

    return (action, lesson) => {
      if (!action) return save();
      const before = snapshot(lesson);
      save();
      const after = snapshot(lesson);
      function emit(type) {
        const detail = {type};
        if (type === 'lesson_complete') detail.lesson = index ? lesson : String(lesson + 1);
        window.dispatchEvent(new CustomEvent('iip-milestone', {detail}));
      }
      if (action === 'start' && !before.started && after.started) emit('course_start');
      if (action === 'start') return;
      if (action === 'lesson' && !before.lesson && after.lesson) emit('lesson_complete');
      if (index && !before.module && after.module) emit('module_complete');
      if (!before.course && after.course) emit('course_complete');
    };
  }

  window.IIPProgress = { observeSave, registry, get, read, href, setResumeLink, watch };
  document.querySelectorAll('[data-course-resume]').forEach(link => {
    watch(link.dataset.courseResume, progress => setResumeLink(link, progress));
  });
})();
