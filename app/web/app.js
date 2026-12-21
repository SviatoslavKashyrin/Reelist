const API = "/api/v1";
const PAGE = 40;
const TOKEN_KEY = "reelist_token";
const $ = (selector) => document.querySelector(selector);

const state = {
  token: localStorage.getItem(TOKEN_KEY),
  user: null,
  list: new Map(), // movie id -> my list entry
  slide: 0,
  recommended: [], // the last ones loaded, shown at once while newer ones are on the way
};
let afterLogin = null;
let registering = false;
let googleCredential = null; // waits for a password sign-in, to be connected to that account
let renderId = 0;

/* ---------- helpers ---------- */

// Text always goes in as text nodes, so titles added by users cannot inject HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined));
  return node;
}

class ApiError extends Error {
  constructor(status) {
    super(`HTTP ${status}`);
    this.status = status;
  }
}

async function api(path, { method = "GET", json, form, file } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (json) headers["Content-Type"] = "application/json";
  const upload = new FormData();
  if (file) upload.append("file", file);
  const body = file ? upload : json ? JSON.stringify(json) : form && new URLSearchParams(form);
  const response = await fetch(API + path, { method, headers, body });
  if (!response.ok) throw new ApiError(response.status);
  return response.status === 204 ? null : response.json();
}

let toastTimer;
function toast(message) {
  $("#toast").textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 3500);
}

const findMovies = ({ q, sort = "popular", kind, genre, limit, offset = 0 }) =>
  api(`/movies?${new URLSearchParams({ ...(q && { q }), ...(kind && { kind }), ...(genre && { genre }), sort, limit, offset })}`);

/* ---------- session ---------- */

function setToken(token) {
  state.token = token;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

function logout() {
  setToken(null);
  state.user = null;
  state.list.clear();
  state.recommended = [];
}

async function loadSession() {
  if (!state.token) return;
  try {
    const user = await api("/users/me");
    const list = new Map();
    let page;
    let offset = 0;
    do {
      page = await api(`/users/me/movies?limit=100&offset=${offset}`);
      page.items.forEach((entry) => list.set(entry.movie.id, entry));
      offset += 100;
    } while (offset < page.total);
    state.user = user;
    state.list = list;
  } catch (error) {
    if (error.status !== 401) throw error;
    logout();
  }
}

function openAuth(register = false, next = null) {
  registering = register;
  afterLogin = next;
  googleCredential = null;
  const form = $("#auth-form");
  $("#auth-title").textContent = register ? "Регистрация" : "Вход";
  $("#login-label").textContent = register ? "Имя пользователя" : "Имя пользователя или email";
  $("#auth-submit").textContent = register ? "Создать аккаунт" : "Войти";
  $("#auth-switch").textContent = register ? "Уже есть аккаунт? Войти" : "Нет аккаунта? Создать";
  $("#auth-error").textContent = "";
  $("#email-field").hidden = !register;
  form.email.disabled = !register;
  const { username, password } = form;
  password.autocomplete = register ? "new-password" : "current-password";
  if (register) {
    username.pattern = "[a-zA-Z0-9_]{3,50}";
    username.title = "От 3 до 50 символов: латинские буквы, цифры и _";
    password.minLength = 8;
  } else {
    username.removeAttribute("pattern");
    username.removeAttribute("title");
    password.removeAttribute("minlength");
  }
  if (!$("#auth-dialog").open) $("#auth-dialog").showModal();
  showGoogleButton(register).catch(() => ($("#google").hidden = true)); // the password form still works
}

let googleReady;
function loadGoogle() {
  googleReady ??= (async () => {
    const { google_client_id: clientId } = await api("/auth/config");
    if (!clientId) return false;
    await new Promise((resolve, reject) => {
      document.head.append(el("script", { src: "https://accounts.google.com/gsi/client", onload: resolve, onerror: reject }));
    });
    google.accounts.id.initialize({ client_id: clientId, callback: loginWithGoogle });
    return true;
  })();
  googleReady.catch(() => (googleReady = null)); // try again next time
  return googleReady;
}

async function showGoogleButton(register) {
  const ready = await loadGoogle();
  $("#google").hidden = !ready;
  if (!ready) return;
  const box = $("#google-button");
  box.replaceChildren();
  google.accounts.id.renderButton(box, {
    theme: "filled_black",
    size: "large",
    locale: "ru",
    text: register ? "signup_with" : "signin_with",
    width: Math.min(400, box.clientWidth),
  });
}

async function finishLogin(token) {
  setToken(token);
  await loadSession();
  const next = afterLogin;
  $("#auth-form").reset();
  $("#auth-dialog").close();
  await render();
  if (next) await next();
}

async function loginWithGoogle({ credential }) {
  $("#auth-error").textContent = "";
  try {
    const { access_token, password_removed } = await api("/auth/google", { method: "POST", json: { credential } });
    await finishLogin(access_token);
    if (password_removed) toast("Google подключён. Старый пароль отключён, новый можно создать в настройках");
  } catch (error) {
    if (error.status === 409) {
      openAuth(false, afterLogin);
      googleCredential = credential;
      $("#auth-error").textContent = "Аккаунт с этим email уже есть. Войдите по паролю один раз, и Google подключится к нему.";
    } else {
      $("#auth-error").textContent = "Не получилось войти через Google. Попробуйте ещё раз.";
    }
  }
}

const AUTH_ERRORS = {
  401: "Неверное имя или пароль",
  409: "Такой email или имя уже заняты",
  422: "Проверьте email, имя (латиница, цифры, _) и пароль (от 8 символов)",
};

$("#auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const email = form.email.value;
  const username = form.username.value.trim();
  const password = form.password.value;
  $("#auth-submit").disabled = true;
  $("#auth-error").textContent = "";
  try {
    if (registering) {
      await api("/auth/register", { method: "POST", json: { email, username, password } });
    }
    const { access_token } = await api("/auth/login", { method: "POST", form: { username, password } });
    const credential = googleCredential;
    await finishLogin(access_token);
    if (credential) {
      await api("/users/me/google", { method: "PUT", json: { credential } }).then(
        () => toast("Google подключён: теперь можно входить через него"),
        () => toast("Вы вошли, но подключить Google не получилось"),
      );
    }
  } catch (error) {
    $("#auth-error").textContent = AUTH_ERRORS[error.status] ?? "Не получилось. Попробуйте ещё раз.";
  } finally {
    $("#auth-submit").disabled = false;
  }
});
$("#auth-switch").addEventListener("click", () => openAuth(!registering, afterLogin));

/* ---------- my list ---------- */

const STATUSES = { want_to_watch: "Хочу посмотреть", watched: "Просмотрено" };

// Without a section a new title goes where the catalog has it, and an old one stays in its place.
async function setStatus(movie, status, rating = null, section = null) {
  if (!state.user) {
    return openAuth(false, () => {
      // Already on the list from before: show it instead of overwriting the saved rating.
      if (state.list.has(movie.id)) return movieDialog.open ? refreshDialog(movie) : openMovie(movie);
      return setStatus(movie, status, rating);
    });
  }
  const before = state.list.get(movie.id);
  await change(async () => {
    const entry = await api(`/users/me/movies/${movie.id}`, { method: "PUT", json: { status, rating, section } });
    state.list.set(movie.id, entry);
    const place = `${STATUSES[status]} → ${KINDS[entry.section]}`;
    if (before && before.section !== entry.section) toast(`Перенесено: ${place}`);
    else if (rating) toast(`Ваша оценка: ${rating}`);
    else toast(`Добавлено: ${place}`);
  });
  refreshDialog(movie);
}

async function removeFromList(movie) {
  await change(async () => {
    try {
      await api(`/users/me/movies/${movie.id}`, { method: "DELETE" });
    } catch (error) {
      if (error.status !== 404) throw error; // already removed in another tab
    }
    state.list.delete(movie.id);
    toast("Убрано из списка");
  });
  refreshDialog(movie);
}

async function change(action) {
  try {
    await action();
    // At once, so that a quick second click does not act on the old state.
    document.querySelectorAll(".card, .progress").forEach((node) => node.redraw?.());
    // Only these pages consist of the user's lists. The others stay as they are, with everything
    // loaded by "Показать ещё".
    if (!["", "list", "profile"].includes(location.hash.split("/")[1] ?? "")) return;
  } catch (error) {
    if (error.status === 401) {
      logout();
      openAuth();
    } else {
      toast("Не удалось сохранить. Попробуйте ещё раз.");
    }
  }
  await render({ keepPlace: true });
}

/* ---------- pieces ---------- */

function art(movie, className = "", label = true, image = movie.poster_url) {
  let hash = 0;
  for (const char of movie.title) hash = (hash * 31 + char.codePointAt(0)) % 360;
  return el("div", { class: `art ${className}`, style: `--h:${hash}` },
    label ? el("b", { "aria-hidden": "true" }, movie.title) : null,
    image
      ? el("img", { src: image, alt: "", loading: "lazy", onerror: (e) => e.target.remove() })
      : null,
  );
}

const tmdbScore = (movie) => (movie.tmdb_rating ? `TMDB ${movie.tmdb_rating.toFixed(1)}` : null);
const scoreClass = (n) => (n >= 8 ? "good" : n <= 4 ? "bad" : "");

function card(movie, note, place) {
  const entry = state.list.get(movie.id);
  const mark = (status, sign, text) => {
    const on = entry?.status === status;
    const label = on ? `Убрать из «${STATUSES[status]}»` : text;
    const onclick = () => {
      if (entry?.rating) openMovie(movie); // do not lose a rating by accident
      else if (on) removeFromList(movie);
      else setStatus(movie, status);
    };
    return el("button", { class: `mark ${on ? "on" : ""}`, title: label, "aria-label": `${label}: ${movie.title}`, "aria-pressed": String(on), onclick }, sign);
  };
  const node = el("article", { class: "card" },
    el("button", { class: "open", onclick: () => openMovie(movie) },
      art(movie),
      place ? el("span", { class: "place", title: `Место в подборке: ${place}` }, String(place)) : null,
      el("h3", {}, movie.title),
      el("small", {}, [movie.is_tv && "Сериал", movie.release_year, tmdbScore(movie)].filter(Boolean).join(", ")),
      note ? el("small", { class: "note" }, note) : null,
    ),
    el("div", { class: "marks" },
      mark("want_to_watch", "+", "Хочу посмотреть"),
      mark("watched", "−", "Уже смотрел"),
    ),
    entry?.rating
      ? el("span", { class: `score ${scoreClass(entry.rating)}`, title: "Ваша оценка" }, String(entry.rating))
      : null,
  );
  node.redraw = () => node.replaceWith(card(movie, note, place));
  return node;
}

const grid = (movies) => el("div", { class: "grid" }, movies.map((m) => card(m)));

function row(title, movies, href, note = () => null) {
  if (!movies.length) return null;
  return el("section", {},
    el("div", { class: "head" }, el("h2", {}, title), href ? el("a", { href }, "Смотреть все") : null),
    el("div", { class: "row", "data-row": title }, movies.map((m) => card(m, note(m)))),
  );
}

function empty(text, ...buttons) {
  return el("div", { class: "empty" }, el("p", {}, text), ...buttons);
}

function actions(movie) {
  const button = (status, text) => {
    const current = state.list.get(movie.id)?.status === status;
    const onclick = () => current || setStatus(movie, status);
    return el("button", { class: "btn", "aria-pressed": String(current), onclick }, text);
  };
  return el("div", { class: "actions" },
    button("want_to_watch", "Хочу посмотреть"),
    button("watched", "Просмотрено"),
  );
}

const subtitle = (movie) => [movie.original_title, movie.is_tv && "сериал", movie.release_year, tmdbScore(movie)].filter(Boolean).join(", ");

function hero(movies) {
  const box = el("div", { class: "hero", role: "group", "aria-label": "Подборка фильмов" });
  const show = (index, focus) => {
    state.slide = (index + movies.length) % movies.length;
    const movie = movies[state.slide];
    const slide = art(movie, "slide", false, movie.backdrop_url);
    slide.append(el("div", { class: "slide-in" },
      el("h1", {}, movie.title),
      el("span", {}, subtitle(movie)),
      movie.overview ? el("p", {}, movie.overview) : null,
      actions(movie),
    ));
    box.replaceChildren(
      slide,
      el("button", { class: "arrow prev", "aria-label": "Предыдущий фильм", onclick: () => show(state.slide - 1, ".prev") }, "‹"),
      el("button", { class: "arrow next", "aria-label": "Следующий фильм", onclick: () => show(state.slide + 1, ".next") }, "›"),
      el("div", { class: "dots" }, movies.map((m, i) =>
        el("button", {
          "aria-label": m.title,
          "aria-current": i === state.slide ? "true" : null,
          onclick: () => show(i, "[aria-current]"),
        }))),
    );
    if (focus) box.querySelector(focus).focus();
  };
  show(state.slide);
  return box;
}

/* ---------- movie dialog ---------- */

const movieDialog = $("#movie-dialog");

// The window has two parts: the top is redrawn when the status or rating changes,
// the extras stay untouched, so a playing trailer is not interrupted.
function openMovie(movie) {
  const extras = el("div", { class: "extras" }, el("p", { class: "muted" }, "Загружаем актёров и трейлер…"));
  movieDialog.replaceChildren(
    el("div", { class: "close-bar" }, el("button", { class: "close", "data-close": "", "aria-label": "Закрыть" }, "×")),
    el("div", { class: "detail" }),
    extras,
  );
  fillDialog(movie);
  movieDialog.showModal();
  movieDialog.scrollTop = 0;
  loadExtras(movie, extras);
}

movieDialog.addEventListener("close", () => movieDialog.replaceChildren()); // stops the trailer

async function loadExtras(movie, extras) {
  let details;
  try {
    details = await api(`/movies/${movie.id}/details`);
  } catch {
    const retry = el("button", { class: "link", onclick: () => loadExtras(movie, extras) }, "Повторить");
    extras.replaceChildren(el("p", { class: "muted" }, "Не удалось загрузить актёров и трейлер. "), retry);
    return;
  }
  const { genres, runtime, seasons, directors, creators, cast, trailer_youtube_id: trailer } = details;
  const hours = Math.floor(runtime / 60);
  const length = runtime && [hours && `${hours} ч`, runtime % 60 && `${runtime % 60} мин`].filter(Boolean).join(" ");
  const facts = [genres.join(", "), seasons && `Сезонов: ${seasons}`, length].filter(Boolean).join(" · ");
  const people = (list) => list.flatMap((d, i) => [i ? ", " : "", el("a", { href: `#/actor/${d.id}` }, d.name)]);
  extras.replaceChildren(...[
    facts && el("p", {}, facts),
    directors.length && el("p", {}, directors.length > 1 ? "Режиссёры: " : "Режиссёр: ", people(directors)),
    creators.length && el("p", {}, creators.length > 1 ? "Создатели: " : "Создатель: ", people(creators)),
    trailer && trailerBox(movie, trailer),
    cast.length && el("h3", {}, "В ролях"),
    cast.length && el("div", { class: "cast" }, cast.map((person) =>
      el("a", { class: "open", href: `#/actor/${person.id}` },
        art({ title: person.name }, "", !person.photo_url, person.photo_url),
        el("b", {}, person.name),
        person.character ? el("small", { class: "muted" }, person.character) : null,
      ))),
  ].filter(Boolean));
}

// YouTube is contacted only after a click.
function trailerBox(movie, id) {
  const play = el("button", { class: "trailer", onclick: () => {
    play.replaceWith(el("iframe", {
      class: "trailer",
      src: `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?autoplay=1&rel=0`,
      title: `Трейлер: ${movie.title}`,
      allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
      allowfullscreen: "",
      referrerpolicy: "strict-origin-when-cross-origin",
    }));
  } },
    movie.backdrop_url ? el("img", { src: movie.backdrop_url, alt: "" }) : null,
    el("span", {}, "▶ Смотреть трейлер"),
  );
  return play;
}

function refreshDialog(movie) {
  if (movieDialog.open) fillDialog(movie);
}

function fillDialog(movie) {
  const entry = state.list.get(movie.id);
  const scores = Array.from({ length: 10 }, (_, i) => i + 1);
  movieDialog.querySelector(".detail").replaceWith(
    el("div", { class: "detail" },
      art(movie),
      el("div", { class: "info" },
        el("h2", {}, movie.title),
        el("p", { class: "muted" }, subtitle(movie)),
        movie.overview ? el("p", {}, movie.overview) : null,
        actions(movie),
        el("div", {},
          el("span", {}, entry?.rating ? `Ваша оценка: ${entry.rating}` : "Смотрели? Поставьте оценку"),
          el("div", { class: "rate" }, scores.map((n) =>
            el("button", {
              "aria-label": `Оценка ${n}`,
              "aria-pressed": String(entry?.rating === n),
              onclick: () => setStatus(movie, "watched", n),
            }, String(n)))),
        ),
        entry ? el("div", {},
          el("span", {}, "Раздел в моём списке"),
          el("div", { class: "tabs genres choice" }, Object.entries(KINDS).map(([key, text]) => {
            const current = entry.section === key;
            const onclick = () => current || setStatus(movie, entry.status, entry.rating, key);
            return el("button", { class: `btn ${current ? "primary" : ""}`, "aria-pressed": String(current), onclick }, text);
          })),
        ) : null,
        entry ? el("button", { class: "link", onclick: () => removeFromList(movie) }, "Убрать из моего списка") : null,
      ),
    ),
  );
}

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-close]")) event.target.closest("dialog").close();
});

/* ---------- pages ---------- */

const pageTitle = (text) => el("h1", { class: "page-title" }, text);

async function loadRecommended() {
  const { user } = state;
  const items = await api("/users/me/recommendations");
  if (state.user === user) state.recommended = items;
}

function recommendedRow() {
  const items = state.recommended.filter((r) => !state.list.has(r.movie.id)).slice(0, 20);
  const reasons = new Map(items.map((r) => [r.movie, because(r)]));
  return row("Вам может понравиться", [...reasons.keys()], "#/recommendations", (m) => reasons.get(m));
}

const because = (item) => `Вы смотрели «${item.because}»`;

// The first time it takes a second or two, so the page does not wait for it.
function recommendedBox() {
  const box = el("div", {}, recommendedRow());
  if (state.user) {
    loadRecommended().then(() => {
      const place = box.querySelector(".row")?.scrollLeft ?? 0;
      box.replaceChildren(...[recommendedRow()].filter(Boolean));
      if (place) box.querySelector(".row")?.scrollTo(place, 0);
    }).catch(() => {}); // the rest of the page is fine without it
  }
  return box;
}

async function recommendationsPage() {
  if (!state.user) return signInFirst("Рекомендации", "Войдите, и мы подберём фильмы по тем, что вы уже посмотрели.");
  const title = pageTitle("Рекомендации");
  await loadRecommended();
  if (!state.recommended.length) {
    return [title, empty("Отметьте несколько фильмов, которые вы посмотрели и которые вам понравились: нажмите − на постере. По ним мы подберём похожие.",
      el("a", { class: "btn", href: "#/collections/top-films" }, "Открыть топ-100"))];
  }
  return [
    title,
    el("p", { class: "muted lead" }, "Подобрано по тому, что вы посмотрели. Ставьте оценки, и рекомендации станут точнее."),
    el("div", { class: "grid" }, state.recommended.map((r) => card(r.movie, because(r)))),
  ];
}

async function homePage() {
  const sorts = ["popular", "new", "top"];
  const pages = await Promise.all(sorts.map((sort) => findMovies({ sort, limit: 20 })));
  const [popular, latest, top] = pages.map((page) => page.items);
  if (!popular.length) return [pageTitle("Reelist"), empty("В каталоге пока нет фильмов.")];
  const withBackdrop = popular.filter((m) => m.backdrop_url);
  const wanted = [...state.list.values()].filter((e) => e.status === "want_to_watch").map((e) => e.movie);
  return [
    hero((withBackdrop.length ? withBackdrop : popular).slice(0, 8)),
    row("Хочу посмотреть", wanted.slice(0, 20), "#/list"),
    recommendedBox(),
    row("Популярное", popular, "#/movies"),
    row("Новинки", latest, "#/movies/new"),
    row("Лучшие по оценкам", top, "#/movies/top"),
  ];
}

const SECTION_SORTS = { popular: "Популярные", new: "Новинки", top: "Лучшие" };
const SORTS = { ...SECTION_SORTS, title: "По алфавиту" };

const KINDS = { film: "Фильмы", series: "Сериалы", cartoon: "Мультфильмы", anime: "Аниме" };

const GENRES = {
  action: "Боевик", adventure: "Приключения", comedy: "Комедия", drama: "Драма", romance: "Мелодрама",
  fantasy: "Фэнтези", scifi: "Фантастика", horror: "Ужасы", thriller: "Триллер", mystery: "Детектив",
  crime: "Криминал", family: "Семейный", kids: "Детский", history: "История", war: "Военный",
  western: "Вестерн", music: "Музыка", documentary: "Документальный", reality: "Реалити-шоу", soap: "Мыльная опера",
};
// Series have their own genres on TMDB: some are missing there and some are joint.
const JOINT_GENRES = { action: "Боевик и приключения", scifi: "Фантастика и фэнтези", war: "Война и политика" };
const KIND_GENRES = {
  film: ["action", "adventure", "comedy", "drama", "romance", "fantasy", "scifi", "horror", "thriller", "mystery", "crime", "family", "history", "war", "western", "music", "documentary"],
  series: ["action", "comedy", "drama", "scifi", "mystery", "crime", "family", "kids", "war", "western", "documentary", "reality", "soap"],
  cartoon: ["action", "adventure", "comedy", "drama", "romance", "fantasy", "scifi", "horror", "mystery", "crime", "family", "music"],
  anime: ["action", "adventure", "comedy", "drama", "romance", "fantasy", "scifi", "horror", "thriller", "mystery", "crime", "family", "music"],
};

async function moviesPage(q, sortArg, kindArg, genreArg) {
  const kind = Object.hasOwn(KINDS, kindArg) ? kindArg : "";
  const genre = kind && KIND_GENRES[kind].includes(genreArg) ? genreArg : "";
  // A section is loaded from TMDB page by page, so it has no alphabetical order.
  const sorts = kind ? SECTION_SORTS : SORTS;
  const sort = Object.hasOwn(sorts, sortArg) ? sortArg : "popular";
  const first = await findMovies({ q, sort, kind, genre, limit: PAGE });
  const link = (newSort, newGenre) => `#/movies/${[newSort, kind, newGenre].filter(Boolean).join("/")}`;
  const switcher = (label, options, selected, href, className = "") =>
    el("div", { class: `tabs ${className}`, role: "group", "aria-label": label }, Object.entries(options).map(([key, text]) => {
      const current = key === selected;
      // Two independent switches: changing one keeps the other. Read the address on click:
      // the page for a quick previous click may still be loading.
      const onclick = (event) => {
        const [, page, nowSort, nowKind = "", nowGenre] = location.hash.split("/");
        if (page === "movies" && nowKind === kind) event.currentTarget.href = href(key, nowSort || "popular", nowGenre);
      };
      const props = { class: `btn ${current ? "primary" : ""}`, href: href(key, sort, genre), onclick, "aria-current": current ? "page" : null };
      return el("a", props, text);
    }));
  const genreNames = kind && Object.fromEntries([["", "Все жанры"], ...KIND_GENRES[kind].map((key) =>
    [key, (kind === "series" && JOINT_GENRES[key]) || GENRES[key]])]);
  const heading = pageTitle(q ? `Поиск: ${q}` : KINDS[kind] ?? "Весь каталог");
  const title = q ? heading : el("div", { class: "page-head" }, heading,
    switcher("Порядок", sorts, sort, (key, _, nowGenre) => link(key, nowGenre), "sorts"));
  const tabs = q ? [] : [
    kind
      ? switcher("Жанр", genreNames, genre, (key, nowSort) => link(nowSort, key), "genres")
      : switcher("Раздел", KINDS, kind, (key) => `#/movies/popular/${key}`),
  ];
  if (!first.total) {
    if (!q) return [title, ...tabs, empty("Здесь пока ничего нет.")];
    const all = el("a", { class: "btn", href: "#/movies" }, "Весь каталог");
    return [title, empty("Ничего не нашлось. Попробуйте другое название.", all)];
  }
  const list = grid(first.items);
  let shown = first.items.length;
  const more = el("button", {
    class: "btn more",
    onclick: async () => {
      more.disabled = true;
      try {
        const page = await findMovies({ q, sort, kind, genre, limit: PAGE, offset: shown });
        list.append(...page.items.map((m) => card(m)));
        shown += page.items.length;
        more.hidden = shown >= page.total || !page.items.length;
      } catch {
        toast("Не удалось загрузить. Попробуйте ещё раз.");
      }
      more.disabled = false;
    },
  }, "Показать ещё");
  more.hidden = shown >= first.total;
  return [title, ...tabs, list, more];
}

const COLLECTIONS = {
  "Лучшее за всё время": { "top-films": "Топ-100 фильмов", "top-series": "Топ-100 сериалов", "top-cartoons": "Топ-100 мультфильмов", "top-anime": "Топ-100 аниме" },
  "По жанрам": { horror: "50 лучших ужасов", scifi: "50 лучших фантастических фильмов", comedy: "50 лучших комедий", thriller: "50 лучших триллеров" },
  "По десятилетиям": { "80s": "50 лучших фильмов 80-х", "90s": "50 лучших фильмов 90-х", "2000s": "50 лучших фильмов 2000-х" },
};

async function collectionsPage() {
  const covers = new Map((await api("/collections")).map((c) => [c.key, c.cover_url]));
  return [pageTitle("Подборки"), ...Object.entries(COLLECTIONS).map(([group, items]) =>
    el("section", {}, el("div", { class: "head" }, el("h2", {}, group)),
      el("div", { class: "covers" }, Object.entries(items).map(([key, title]) =>
        el("a", { class: "cover", href: `#/collections/${key}` },
          art({ title }, "", false, covers.get(key)), el("h3", {}, title))))))];
}

function progress(movies) {
  if (!state.user) {
    return el("p", { class: "progress" }, el("button", { class: "link", onclick: () => openAuth() }, "Войдите"), " и отмечайте, что уже посмотрели.");
  }
  const seen = movies.filter((m) => state.list.get(m.id)?.status === "watched").length;
  const node = el("div", { class: "progress" },
    el("span", {}, `Просмотрено ${seen} из ${movies.length}`),
    el("progress", { max: String(movies.length), value: String(seen), "aria-label": "Просмотрено" }),
  );
  node.redraw = () => node.replaceWith(progress(movies));
  return node;
}

async function collectionPage(key) {
  const back = el("a", { class: "link back", href: "#/collections" }, "Все подборки");
  const title = Object.values(COLLECTIONS).find((items) => Object.hasOwn(items, key))?.[key];
  if (!title) return [pageTitle("Такой подборки нет"), back];
  const movies = await api(`/collections/${key}`);
  if (!movies.length) return [pageTitle(title), back, empty("Пока не получилось собрать подборку. Попробуйте позже.")];
  return [
    pageTitle(title),
    back,
    progress(movies),
    el("div", { class: "grid" }, movies.map((m, i) => card(m, null, i + 1))),
    el("p", { class: "muted about" }, "Места зависят от оценки на TMDB и числа голосов."),
  ];
}

function listPage(tab, sectionArg) {
  if (!state.user) return signInFirst("Мой список", "Войдите, чтобы сохранять фильмы и ставить оценки.");
  const status = tab === "watched" ? "watched" : "want_to_watch";
  const section = Object.hasOwn(KINDS, sectionArg) ? sectionArg : "";
  const moviesIn = (s, kind) => [...state.list.values()]
    .filter((e) => e.status === s && (!kind || e.section === kind)).map((e) => e.movie);
  const address = (s, kind) => `#/list/${s === "watched" ? "watched" : "want"}${kind ? `/${kind}` : ""}`;
  const link = (text, s, kind, current) => {
    const props = { class: `btn ${current ? "primary" : ""}`, href: address(s, kind), "aria-current": current ? "page" : null };
    return el("a", props, `${text}: ${moviesIn(s, kind).length}`);
  };
  const head = el("div", { class: "page-head" }, pageTitle("Мой список"),
    el("div", { class: "tabs sorts", role: "group", "aria-label": "Список" },
      Object.entries(STATUSES).map(([key, text]) => link(text, key, section, key === status))),
  );
  const pills = el("div", { class: "tabs genres", role: "group", "aria-label": "Раздел" },
    Object.entries({ "": "Все", ...KINDS }).map(([key, text]) => link(text, status, key, key === section)));

  if (!moviesIn(status, section).length) {
    const hint = status === "watched"
      ? "Нажмите − на постере, если уже смотрели."
      : "Нажмите + на постере, чтобы добавить.";
    const href = section ? `#/movies/popular/${section}` : "#/movies";
    return [head, pills, empty(hint, el("a", { class: "btn", href }, "Открыть каталог"))];
  }
  if (section) return [head, pills, grid(moviesIn(status, section))];
  // Everything at once, but still not mixed: each section under its own heading.
  return [head, pills, ...Object.entries(KINDS).map(([kind, text]) => {
    const movies = moviesIn(status, kind);
    return movies.length ? el("section", {}, el("div", { class: "head" }, el("h2", {}, text)), grid(movies)) : null;
  })];
}

const actorCard = (actor) =>
  el("a", { class: "card open", href: `#/actor/${actor.id}` },
    art({ title: actor.name }, "", !actor.photo_url, actor.photo_url),
    el("h3", {}, actor.name),
    actor.original_name && actor.original_name !== actor.name ? el("small", {}, actor.original_name) : null,
  );

// The search text lives in the address, so "back" from an actor returns to the same results.
async function actorsPage(query) {
  const list = el("div", { class: "grid" });
  const nothing = empty("Никого не нашлось. Попробуйте другое имя.");
  const more = el("button", { class: "btn more" }, "Показать ещё");
  let page = 1;
  let request = 0;
  const load = async (q, number) => {
    const id = ++request;
    more.disabled = true;
    try {
      const data = await api(`/actors?${new URLSearchParams({ ...(q && { q }), page: number })}`);
      if (id !== request) return; // the text has changed meanwhile
      const cards = data.items.map(actorCard);
      if (number === 1) list.replaceChildren(...cards);
      else list.append(...cards);
      page = number;
      more.hidden = !data.has_more;
      nothing.hidden = list.childElementCount > 0;
    } finally {
      if (id === request) more.disabled = false;
    }
  };
  const failed = () => toast("Не удалось загрузить. Попробуйте ещё раз.");
  more.addEventListener("click", () => load(query, page + 1).catch(failed));
  let timer;
  const oninput = (event) => {
    query = event.target.value.trim();
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (!input.isConnected) return; // already on another page
      history.replaceState(null, "", query ? `#/actors/${encodeURIComponent(query)}` : "#/actors");
      load(query, 1).catch(failed);
    }, 300);
  };
  const input = el("input", { class: "find", type: "search", value: query, maxlength: "100", placeholder: "Найти актёра", "aria-label": "Найти актёра", autocomplete: "off", oninput });
  await load(query, 1);
  return [pageTitle("Актёры"), input, nothing, list, more];
}

const longDate = (date) => new Date(date).toLocaleDateString("ru", { day: "numeric", month: "long", year: "numeric" });

async function actorPage(id) {
  const actor = await api(`/actors/${encodeURIComponent(id)}`);
  const movies = actor.roles.map((role) => role.movie);
  const known = movies.filter((m) => m.tmdb_votes >= 100).sort((a, b) => b.tmdb_votes - a.tmdb_votes).slice(0, 12);
  const facts = [
    actor.birthday && `Дата рождения: ${longDate(actor.birthday)}`,
    actor.deathday && `Дата смерти: ${longDate(actor.deathday)}`,
    actor.place_of_birth && `Место рождения: ${actor.place_of_birth}`,
  ].filter(Boolean);
  const long = (actor.biography?.length ?? 0) > 600;
  const bio = actor.biography ? el("p", { class: `bio ${long ? "short" : ""}` }, actor.biography) : null;
  const expand = el("button", { class: "link", onclick: () => { bio.classList.remove("short"); expand.remove(); } }, "Читать полностью");
  return [
    el("div", { class: "person" },
      art({ title: actor.name }, "", !actor.photo_url, actor.photo_url),
      el("div", { class: "info" },
        el("h1", {}, actor.name),
        actor.original_name && actor.original_name !== actor.name ? el("p", { class: "muted" }, actor.original_name) : null,
        facts.map((fact) => el("p", {}, fact)),
        bio,
        long ? expand : null,
      ),
    ),
    movies.length > 12 ? row("Самые известные", known) : null,
    el("section", {},
      el("div", { class: "head" }, el("h2", {}, `Фильмография: ${movies.length}`)),
      movies.length
        ? el("div", { class: "grid" }, actor.roles.map((role) => card(role.movie, role.character)))
        : empty("Фильмов с этим актёром не нашлось."),
    ),
  ];
}

const watchedMovies = () => [...state.list.values()].filter((e) => e.status === "watched");

function signInFirst(title, text) {
  const login = el("button", { class: "btn primary", onclick: () => openAuth() }, "Войти");
  return [pageTitle(title), empty(text, login)];
}

function signOut() {
  logout();
  render();
}

const avatar = ({ username, avatar_url }, className = "") =>
  el("div", { class: `avatar ${className}`, "aria-hidden": "true" },
    avatar_url ? el("img", { src: avatar_url, alt: "" }) : username[0].toUpperCase());

function profilePage() {
  if (!state.user) return signInFirst("Профиль", "Войдите, чтобы открыть свой профиль.");
  const { username, created_at } = state.user;
  const watched = watchedMovies();
  const rated = watched.filter((e) => e.rating);
  const average = rated.reduce((sum, e) => sum + e.rating, 0) / rated.length;
  const since = longDate(created_at);
  const recent = [...watched].sort((a, b) => b.watched_at.localeCompare(a.watched_at));
  const best = rated.filter((e) => e.rating >= 8).sort((a, b) => b.rating - a.rating);
  const movies = (entries) => entries.slice(0, 20).map((e) => e.movie);
  return [
    el("div", { class: "profile" },
      el("a", { href: "#/settings", title: "Сменить фото", "aria-label": "Сменить фото" }, avatar(state.user)),
      el("div", {}, el("h1", {}, username), el("p", { class: "muted" }, `На Reelist с ${since}`)),
      // The hover menu does not exist on touch screens, so its links are here too.
      el("div", { class: "actions" },
        el("a", { class: "btn", href: "#/list" }, "Мой список"),
        el("a", { class: "btn", href: "#/settings" }, "Настройки"),
        el("button", { class: "link", onclick: signOut }, "Выйти"),
      ),
    ),
    el("div", { class: "stats" },
      el("a", { href: "#/list" }, el("b", {}, String(state.list.size - watched.length)), "Хочу посмотреть"),
      el("a", { href: "#/list/watched" }, el("b", {}, String(watched.length)), "Просмотрено"),
      el("div", {}, el("b", {}, rated.length ? average.toFixed(1) : "–"), "Средняя оценка"),
    ),
    row("Недавно просмотренные", movies(recent), "#/list/watched"),
    row("Любимые", movies(best)),
    watched.length ? null : el("section", {}, empty("Отметьте просмотренные фильмы, и они появятся здесь.", el("a", { class: "btn", href: "#/movies" }, "Выбрать фильм"))),
  ];
}

function settingsForm(title, submit, errors, fields, save) {
  const error = el("p", { class: "error", role: "alert" });
  const button = el("button", { class: "btn primary" }, submit);
  const onsubmit = async (event) => {
    event.preventDefault();
    button.disabled = true;
    error.textContent = "";
    try {
      await save(event.target);
    } catch (e) {
      if (e.status === 401) {
        signOut();
        openAuth();
      }
      error.textContent = errors[e.status] ?? "Не удалось сохранить. Попробуйте ещё раз.";
    }
    button.disabled = false;
  };
  const inputs = fields.map(([text, props]) => el("label", {}, text, el("input", { required: "", ...props })));
  return el("form", { class: "form", onsubmit }, el("h2", {}, title), inputs, error, button);
}

const MAX_AVATAR = 10 * 1024 * 1024;

function avatarSettings() {
  const box = el("div", { class: "form" });
  // Redraws only itself, so text typed in the other forms is not lost.
  const show = () => {
    const error = el("p", { class: "error", role: "alert" });
    const save = async (request, done) => {
      const buttons = box.querySelectorAll("button");
      buttons.forEach((b) => (b.disabled = true));
      error.textContent = "";
      try {
        state.user = await api("/users/me/avatar", request);
        renderAccount();
        show();
        toast(done);
      } catch (e) {
        if (e.status === 401) {
          signOut();
          openAuth();
        }
        error.textContent = e.status === 422 ? "Нужна картинка JPEG, PNG, WebP или GIF до 10 МБ." : "Не удалось сохранить. Попробуйте ещё раз.";
        buttons.forEach((b) => (b.disabled = false));
      }
    };
    const input = el("input", { type: "file", accept: "image/jpeg,image/png,image/webp,image/gif", hidden: "", onchange: () => {
      const [file] = input.files;
      input.value = ""; // so that the same file can be chosen again
      if (!file) return;
      if (file.size > MAX_AVATAR) error.textContent = "Файл слишком большой: можно до 10 МБ.";
      else save({ method: "PUT", file }, "Фото обновлено");
    } });
    const { avatar_url: current } = state.user;
    box.replaceChildren(
      el("h2", {}, "Фото профиля"),
      el("div", { class: "avatar-row" }, avatar(state.user),
        el("div", { class: "actions" },
          el("button", { class: "btn primary", type: "button", onclick: () => input.click() }, current ? "Сменить фото" : "Загрузить фото"),
          current ? el("button", { class: "link", type: "button", onclick: () => save({ method: "DELETE" }, "Фото удалено") }, "Удалить") : null,
        ),
      ),
      el("p", { class: "muted" }, "JPEG, PNG, WebP или GIF до 10 МБ. Возьмём середину картинки."),
      input,
      error,
    );
  };
  show();
  return box;
}

function settingsPage() {
  if (!state.user) return signInFirst("Настройки", "Войдите, чтобы изменить настройки.");
  const account = settingsForm("Аккаунт", "Сохранить", AUTH_ERRORS, [
    ["Имя пользователя", { name: "username", value: state.user.username, autocomplete: "username", pattern: "[a-zA-Z0-9_]{3,50}", title: "От 3 до 50 символов: латинские буквы, цифры и _" }],
    ["Email", { name: "email", type: "email", value: state.user.email, autocomplete: "email" }],
  ], async (form) => {
    const json = { username: form.username.value, email: form.email.value };
    state.user = await api("/users/me", { method: "PUT", json });
    renderAccount();
    toast("Настройки сохранены");
  });
  const errors = { 403: "Текущий пароль неверный", 422: "Новый пароль: от 8 до 128 символов" };
  const had = state.user.has_password; // no password if the account was made with Google
  const password = settingsForm("Пароль", had ? "Сменить пароль" : "Создать пароль", errors, [
    ...(had ? [["Текущий пароль", { name: "current", type: "password", autocomplete: "current-password" }]] : []),
    ["Новый пароль, от 8 символов", { name: "next", type: "password", autocomplete: "new-password", minlength: "8", maxlength: "128" }],
  ], async (form) => {
    const json = { current_password: form.current?.value, new_password: form.next.value };
    await api("/users/me/password", { method: "PUT", json });
    form.reset();
    toast(had ? "Пароль изменён" : "Пароль создан");
    if (!had) {
      state.user.has_password = true;
      render({ keepPlace: true });
    }
  });
  return [pageTitle("Настройки"), el("div", { class: "settings" }, avatarSettings(), account, password)];
}

function renderAccount() {
  if (!state.user) {
    $("#account").replaceChildren(el("button", { class: "btn primary", onclick: () => openAuth() }, "Войти"));
    return;
  }
  const { username } = state.user;
  const page = location.hash.split("/")[1];
  const link = (name, text) =>
    el("a", { href: `#/${name}`, "aria-current": page === name ? "page" : null }, text);
  $("#account").replaceChildren(el("div", { class: "drop" },
    el("a", { class: "drop-top", href: "#/profile", title: "Мой профиль" }, avatar(state.user, "small"), el("span", {}, username)),
    el("div", { class: "menu" }, el("div", { class: "menu-in" },
      link("list", "Мой список"),
      link("recommendations", "Рекомендации"),
      link("settings", "Настройки"),
      el("button", { onclick: signOut }, "Выйти"),
    )),
  ));
}

async function render({ keepPlace = false } = {}) {
  const id = ++renderId;
  const [page = "", arg = "", arg2 = "", arg3 = ""] = location.hash.replace(/^#\/?/, "").split("/");
  renderAccount();
  const section = { movies: Object.hasOwn(KINDS, arg2) ? arg2 : "movies", actors: "actors", actor: "actors", collections: "collections" }[page];
  document.querySelectorAll("[data-nav]").forEach((a) => {
    if (a.dataset.nav === section || (section && section !== "collections" && a.dataset.nav === "catalog")) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });

  let content;
  try {
    const q = page === "search" ? decodeURIComponent(arg) : "";
    const input = $("#search").q;
    if (document.activeElement !== input) input.value = q;
    if (page === "list") content = listPage(arg, arg2);
    else if (page === "recommendations") content = await recommendationsPage();
    else if (page === "collections") content = arg ? await collectionPage(arg) : await collectionsPage();
    else if (page === "actors") content = await actorsPage(decodeURIComponent(arg));
    else if (page === "actor") content = await actorPage(arg);
    else if (page === "profile") content = profilePage();
    else if (page === "settings") content = settingsPage();
    else if (page === "movies" || q) content = await moviesPage(q, page === "movies" ? arg : "", page === "movies" ? arg2 : "", arg3);
    else content = await homePage();
  } catch {
    const retry = el("button", { class: "btn", onclick: () => render() }, "Повторить");
    content = [pageTitle("Не удалось загрузить страницу"), empty("Попробуйте ещё раз немного позже.", retry)];
  }
  if (id !== renderId) return; // a newer page was requested meanwhile

  const y = scrollY;
  const rowPlaces = new Map([...document.querySelectorAll(".row")].map((r) => [r.dataset.row, r.scrollLeft]));
  $("#main").replaceChildren(...content.filter(Boolean));
  if (keepPlace) {
    document.querySelectorAll(".row").forEach((r) => (r.scrollLeft = rowPlaces.get(r.dataset.row) ?? 0));
  }
  scrollTo(0, keepPlace ? y : 0);
}

/* ---------- start ---------- */

const catalog = $("#catalog");
catalog.addEventListener("click", (event) => {
  const onButton = event.target.closest(".drop-top");
  // Without a mouse there is no hover: the first tap only opens the menu.
  if (onButton && matchMedia("(hover: none)").matches) {
    event.preventDefault();
    catalog.classList.remove("closed");
  } else {
    catalog.classList.add("closed");
    document.activeElement.blur();
  }
});
catalog.addEventListener("pointerleave", () => catalog.classList.remove("closed"));

let searchTimer;
function goSearch() {
  clearTimeout(searchTimer);
  const q = $("#search").q.value.trim();
  if (q) location.hash = `#/search/${encodeURIComponent(q)}`;
  else if (location.hash.startsWith("#/search")) location.hash = "#/movies";
}
$("#search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(goSearch, 300);
});
$("#search").addEventListener("submit", (event) => {
  event.preventDefault();
  goSearch();
});
addEventListener("hashchange", () => {
  movieDialog.close(); // an actor was chosen in it, or "back" was pressed
  clearTimeout(searchTimer); // a search still being typed must not undo this navigation
  render();
});

try {
  await loadSession();
} catch {
  toast("Не удалось загрузить ваш список. Обновите страницу.");
}
render();
