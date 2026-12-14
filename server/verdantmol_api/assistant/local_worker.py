"""Answer one question with the local model, in its own process.

Reads a JSON job on stdin (model_path, system, user, schema, max_tokens, gpu)
and prints the model's reply on stdout. Run by local_model.generate().
"""

import json
import sys


def main() -> None:
    """Read one job as JSON on stdin, answer it with the local model, print JSON on stdout."""
    job = json.load(sys.stdin)
    from llama_cpp import Llama, LlamaGrammar

    llm = Llama(
        model_path=job["model_path"],
        n_ctx=4096,
        n_gpu_layers=-1 if job.get("gpu") else 0,
        verbose=False,
    )
    reply = llm.create_chat_completion(
        messages=[{"role": "system", "content": job["system"]}, {"role": "user", "content": job["user"]}],
        # The reply is held to the JSON schema token by token, so it can
        # only name tools from the list it was given.
        grammar=LlamaGrammar.from_json_schema(json.dumps(job["schema"]), verbose=False),
        temperature=0.2,
        max_tokens=job["max_tokens"],
    )
    sys.stdout.write(reply["choices"][0]["message"]["content"] or "")


if __name__ == "__main__":
    main()
