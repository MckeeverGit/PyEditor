// {{title}}
// Author:  {{author}}
// Created: {{date}}

const button = document.querySelector("#hello-button");

function sayHello() {
    {{cursor}}alert("Hello from {{title}}!");
}

if (button) {
    button.addEventListener("click", sayHello);
}
