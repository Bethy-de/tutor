import { Link } from "react-router-dom";
import Shell from "../components/Shell";
import { buttonClass } from "../components/ui";
import { homeFor, useAuth } from "../hooks/useAuth";

export default function Home() {
  const { me, config } = useAuth();
  const parentTo = !me ? "/register?role=PARENT" : me.role === "PARENT" ? "/parent/new" : homeFor(me);
  const teacherTo = !me ? "/register?role=TEACHER" : me.role === "TEACHER" ? "/teacher/jobs" : homeFor(me);
  return (
    <Shell wide>
      <section className="sheet">
        <h1 className="max-w-xl">A tutor for your child, close to home</h1>
        <p className="mt-4 max-w-lg text-lg leading-8">
          Tell us your neighborhood, your schedule and what you will pay per hour. We check each request and each teacher before anyone is matched.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link to={parentTo} className={buttonClass("primary")}>Find a teacher</Link>
          <Link to={teacherTo} className={buttonClass("outline")}>Find tutoring work</Link>
          {config.bot_username && <a className={buttonClass("accent")} href={`https://t.me/${config.bot_username}`} target="_blank" rel="noreferrer">Use our Telegram bot</a>}
        </div>
      </section>
      <div className="mt-10 grid gap-10 md:grid-cols-2">
        {[["For parents", ["Send a request with your schedule, rate and home location.", "We review it and post the job without your name, phone or map point.", "When a teacher is confirmed, you get their name and phone number."]],
          ["For teachers", ["Create a profile and apply to jobs near you.", "After approval, pay the one-time commission: half of the first month's estimated pay.", "Once we confirm the payment, you receive the family's contact and location."]]].map(([title, steps]) => (
          <section key={title as string}>
            <h2>{title}</h2>
            <ol className="mt-3 list-decimal space-y-3 pl-5 marker:font-bold marker:text-margin">
              {(steps as string[]).map((s) => <li key={s}>{s}</li>)}
            </ol>
          </section>
        ))}
      </div>
    </Shell>
  );
}
