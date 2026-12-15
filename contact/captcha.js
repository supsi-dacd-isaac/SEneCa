// One execution per submission. Load Google only after a valid local form submit.
let loading

function loadEnterprise(siteKey) {
  if (window.grecaptcha?.enterprise) return Promise.resolve(window.grecaptcha.enterprise)
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const script = document.createElement("script")
      script.src = "https://www.google.com/recaptcha/enterprise.js?render=" + encodeURIComponent(siteKey)
      script.async = true
      script.onload = () => resolve(window.grecaptcha?.enterprise)
      script.onerror = () => {
        loading = undefined
        script.remove()
        reject(new Error("reCAPTCHA unavailable"))
      }
      document.head.appendChild(script)
    })
  }
  return loading
}

export default function ({parentElement, data, setTriggerValue}) {
  const trap = parentElement.querySelector("input")
  const {request, siteKey, action} = data
  if (!request || trap.dataset.request === request) return
  trap.dataset.request = request
  let finished = false
  const submit = token => {
    if (finished || !trap.isConnected || trap.dataset.request !== request) return
    finished = true
    clearTimeout(timeout)
    setTriggerValue("proof", {request, token})
  }
  const timeout = setTimeout(() => {
    loading = undefined
    submit("")
  }, 15000)
  if (trap.value) {
    submit("")
    return
  }
  loadEnterprise(siteKey)
    .then(api => new Promise(resolve => api.ready(() => resolve(api))))
    .then(api => api.execute(siteKey, {action}))
    .then(submit)
    .catch(() => submit(""))
}
